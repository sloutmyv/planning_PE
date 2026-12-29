"""Planificateur et exécution automatique de la génération des navettes par service."""
import asyncio
import calendar
from datetime import date, datetime, time, timedelta, timezone
import logging
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import redis.asyncio as aioredis
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.service import Service
from app.models.transport import Transport
from app.models.transport_config import TransportConfig
from app.services.transport_generator import generate_transports

logger = logging.getLogger(__name__)

_DEFAULT_TZ = "Pacific/Noumea"
_DEFAULT_FREQUENCY = "daily"
_DEFAULT_TIME = time(0, 0)
_DEFAULT_WEEKDAY = 0
_DEFAULT_HORIZON_MOIS = 2
_DEFAULT_PURGE = True
_LOCK_TTL_SECONDS = 300


def resolve_service_tz(fuseau_horaire: str | None) -> ZoneInfo:
    """Résout le fuseau horaire d'un service avec repli sûr vers Pacific/Noumea puis UTC."""
    for candidate in (fuseau_horaire, _DEFAULT_TZ):
        if candidate and candidate.strip():
            try:
                return ZoneInfo(candidate.strip())
            except (ZoneInfoNotFoundError, ValueError):
                continue
    return timezone.utc  # type: ignore[return-value]


def compute_horizon_bounds(
    today_local: date, horizon_mois: int
) -> tuple[date, date, date]:
    """Retourne (premier_jour_M, today_local, dernier_jour_M+horizon-1)."""
    months = max(1, min(6, int(horizon_mois or _DEFAULT_HORIZON_MOIS)))
    first_day_of_m = today_local.replace(day=1)
    total_months = (today_local.year * 12 + (today_local.month - 1)) + (months - 1)
    end_year, end_month_zero = divmod(total_months, 12)
    end_month = end_month_zero + 1
    end_last_day = calendar.monthrange(end_year, end_month)[1]
    end_date = date(end_year, end_month, end_last_day)
    return first_day_of_m, today_local, end_date


def _periodic_candidates(
    anchor_date: date,
    exec_time: time,
    step_minutes: int,
    tz: ZoneInfo,
) -> list[datetime]:
    base_min = (exec_time.hour * 60 + exec_time.minute) % step_minutes
    items: list[datetime] = []
    for day_offset in (-1, 0, 1):
        d = anchor_date + timedelta(days=day_offset)
        minute_of_day = base_min
        while minute_of_day < 1440:
            hh, mm = divmod(minute_of_day, 60)
            items.append(datetime.combine(d, time(hh, mm), tzinfo=tz))
            minute_of_day += step_minutes
    return items


def compute_latest_trigger_local(
    frequency: str,
    exec_time: time,
    weekday: int | None,
    now_local: datetime,
) -> datetime:
    """Retourne le dernier instant de déclenchement <= now_local dans le fuseau du service."""
    tz = now_local.tzinfo or timezone.utc
    if frequency == "every_6h":
        candidates = _periodic_candidates(now_local.date(), exec_time, 360, tz)  # type: ignore[arg-type]
        past = [c for c in candidates if c <= now_local]
        return max(past)
    if frequency == "every_12h":
        candidates = _periodic_candidates(now_local.date(), exec_time, 720, tz)  # type: ignore[arg-type]
        past = [c for c in candidates if c <= now_local]
        return max(past)
    if frequency == "weekly":
        target_wd = int(weekday) if weekday is not None else _DEFAULT_WEEKDAY
        target_wd = max(0, min(6, target_wd))
        diff = (now_local.weekday() - target_wd) % 7
        candidate = datetime.combine(
            now_local.date() - timedelta(days=diff), exec_time, tzinfo=tz
        )
        if candidate > now_local:
            candidate -= timedelta(days=7)
        return candidate
    # daily (défaut)
    candidate = datetime.combine(now_local.date(), exec_time, tzinfo=tz)
    if candidate > now_local:
        candidate -= timedelta(days=1)
    return candidate


def compute_next_trigger_utc(
    *,
    enabled: bool,
    actif: bool,
    frequency: str,
    exec_time: time,
    weekday: int | None,
    tz: ZoneInfo,
    now_utc: datetime | None = None,
) -> datetime | None:
    """Retourne le prochain instant de déclenchement en UTC (ou None si désactivé)."""
    if not actif or not enabled:
        return None
    ref_utc = now_utc or datetime.now(timezone.utc)
    now_local = ref_utc.astimezone(tz)
    if frequency == "every_6h":
        candidates = _periodic_candidates(now_local.date(), exec_time, 360, tz)
        future = [c for c in candidates if c > now_local]
        return min(future).astimezone(timezone.utc)
    if frequency == "every_12h":
        candidates = _periodic_candidates(now_local.date(), exec_time, 720, tz)
        future = [c for c in candidates if c > now_local]
        return min(future).astimezone(timezone.utc)
    if frequency == "weekly":
        target_wd = int(weekday) if weekday is not None else _DEFAULT_WEEKDAY
        target_wd = max(0, min(6, target_wd))
        diff = (target_wd - now_local.weekday()) % 7
        candidate = datetime.combine(
            now_local.date() + timedelta(days=diff), exec_time, tzinfo=tz
        )
        if candidate <= now_local:
            candidate += timedelta(days=7)
        return candidate.astimezone(timezone.utc)
    # daily (défaut)
    candidate = datetime.combine(now_local.date(), exec_time, tzinfo=tz)
    if candidate <= now_local:
        candidate += timedelta(days=1)
    return candidate.astimezone(timezone.utc)


def extract_effective_schedule(cfg: TransportConfig | None) -> dict[str, Any]:
    """Extrait les paramètres effectifs de planification (avec défauts si pas de ligne DB)."""
    return {
        "actif": cfg.actif if cfg is not None and cfg.actif is not None else True,
        "auto_generate_enabled": (
            cfg.auto_generate_enabled
            if cfg is not None and cfg.auto_generate_enabled is not None
            else True
        ),
        "auto_generate_frequency": (
            cfg.auto_generate_frequency
            if cfg is not None and cfg.auto_generate_frequency is not None
            else _DEFAULT_FREQUENCY
        ),
        "auto_generate_time": (
            cfg.auto_generate_time
            if cfg is not None and cfg.auto_generate_time is not None
            else _DEFAULT_TIME
        ),
        "auto_generate_weekday": (
            cfg.auto_generate_weekday
            if cfg is not None and cfg.auto_generate_weekday is not None
            else _DEFAULT_WEEKDAY
        ),
        "horizon_mois": (
            int(cfg.horizon_mois)
            if cfg is not None and cfg.horizon_mois is not None
            else _DEFAULT_HORIZON_MOIS
        ),
        "purge_previous_months": (
            cfg.purge_previous_months
            if cfg is not None and cfg.purge_previous_months is not None
            else _DEFAULT_PURGE
        ),
        "last_auto_generated_at": (
            cfg.last_auto_generated_at if cfg is not None else None
        ),
        "last_auto_generate_summary": (
            cfg.last_auto_generate_summary if cfg is not None else None
        ),
    }


def is_service_due(
    cfg: TransportConfig | None,
    tz: ZoneInfo,
    now_utc: datetime,
) -> bool:
    """Indique si la génération automatique est due pour un service."""
    eff = extract_effective_schedule(cfg)
    if not eff["actif"] or not eff["auto_generate_enabled"]:
        return False
    last_run: datetime | None = eff["last_auto_generated_at"]
    if last_run is None:
        return True
    now_local = now_utc.astimezone(tz)
    latest_trigger = compute_latest_trigger_local(
        eff["auto_generate_frequency"],
        eff["auto_generate_time"],
        eff["auto_generate_weekday"],
        now_local,
    )
    return last_run.astimezone(tz) < latest_trigger


def _format_summary(
    date_debut: date,
    date_fin: date,
    purged_old: int,
    gen: dict[str, Any],
) -> str:
    parts = [
        f"Du {date_debut.strftime('%d/%m/%Y')} au {date_fin.strftime('%d/%m/%Y')}",
        f"+{gen['to_create']} créés",
        f"{gen['to_update']} maj",
        f"{gen['to_delete']} suppr.",
    ]
    if purged_old > 0:
        parts.append(f"{purged_old} purgés (M-1)")
    if gen["preserved"] > 0:
        parts.append(f"{gen['preserved']} manuels conservés")
    if gen.get("skipped_no_trajet", 0) > 0:
        parts.append(f"{gen['skipped_no_trajet']} sans trajet")
    return " · ".join(parts)


async def run_auto_generate_for_service(
    db: AsyncSession,
    service: Service,
    cfg: TransportConfig | None,
    *,
    now_utc: datetime | None = None,
    conserver_modifications: bool = True,
) -> dict[str, Any]:
    """Purge éventuellement M-1 et régénère [jour J, fin M+horizon-1] pour un service."""
    ref_utc = now_utc or datetime.now(timezone.utc)
    tz = resolve_service_tz(service.fuseau_horaire)
    today_local = ref_utc.astimezone(tz).date()
    eff = extract_effective_schedule(cfg)

    first_day_of_m, start_date, end_date = compute_horizon_bounds(
        today_local, eff["horizon_mois"]
    )
    purged_old = 0
    if eff["purge_previous_months"]:
        del_res = await db.execute(
            delete(Transport).where(
                Transport.service_id == service.id,
                Transport.date < first_day_of_m,
            )
        )
        purged_old = int(del_res.rowcount or 0)
        if purged_old > 0:
            await db.flush()

    gen = await generate_transports(
        db,
        None,
        service_id=service.id,
        date_debut=start_date,
        date_fin=end_date,
        equipe_ids=None,
        conserver_modifications=conserver_modifications,
        dry_run=False,
    )

    summary = _format_summary(start_date, end_date, purged_old, gen)

    if cfg is None:
        cfg = (
            await db.execute(
                select(TransportConfig).where(TransportConfig.service_id == service.id)
            )
        ).scalar_one_or_none()
    if cfg is None:
        cfg = TransportConfig(
            service_id=service.id,
            actif=True,
            auto_generate_enabled=True,
            auto_generate_frequency=_DEFAULT_FREQUENCY,
            auto_generate_time=_DEFAULT_TIME,
            auto_generate_weekday=_DEFAULT_WEEKDAY,
            horizon_mois=_DEFAULT_HORIZON_MOIS,
            purge_previous_months=_DEFAULT_PURGE,
        )
        db.add(cfg)

    cfg.last_auto_generated_at = ref_utc
    cfg.last_auto_generate_summary = summary
    await db.commit()

    return {
        "service_id": service.id,
        "service_nom": service.nom,
        "date_debut": start_date,
        "date_fin": end_date,
        "purged_old": purged_old,
        "to_create": gen["to_create"],
        "to_update": gen["to_update"],
        "to_delete": gen["to_delete"],
        "preserved": gen["preserved"],
        "skipped_no_arret": gen["skipped_no_arret"],
        "skipped_no_trajet": gen.get("skipped_no_trajet", 0),
        "unmatched_samples": gen.get("unmatched_samples", []),
        "total_targeted": gen["total_targeted"],
        "last_auto_generated_at": ref_utc,
        "summary": summary,
    }


async def _acquire_redis_lock(service_id: int) -> tuple[aioredis.Redis | None, bool]:
    """Tente d'acquérir un verrou distribué Redis pour éviter une double exécution multi-worker."""
    client: aioredis.Redis | None = None
    lock_key = f"planning_pe:transport_autogen_lock:{service_id}"
    try:
        client = aioredis.from_url(settings.REDIS_URL, socket_connect_timeout=2)
        acquired = await client.set(lock_key, "1", nx=True, ex=_LOCK_TTL_SECONDS)
        if acquired:
            return client, True
        await client.aclose()
        return None, False
    except Exception:
        if client is not None:
            try:
                await client.aclose()
            except Exception:
                pass
        return None, True


async def _release_redis_lock(client: aioredis.Redis | None, service_id: int) -> None:
    if client is None:
        return
    try:
        await client.delete(f"planning_pe:transport_autogen_lock:{service_id}")
    except Exception:
        pass
    finally:
        try:
            await client.aclose()
        except Exception:
            pass


async def run_due_transport_generations(now_utc: datetime | None = None) -> int:
    """Exécute la génération automatique pour tous les services dont l'échéance est passée."""
    ref_utc = now_utc or datetime.now(timezone.utc)
    executed = 0

    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(Service, TransportConfig)
                .outerjoin(TransportConfig, TransportConfig.service_id == Service.id)
                .order_by(Service.id.asc())
            )
        ).all()

        for service, cfg in rows:
            tz = resolve_service_tz(service.fuseau_horaire)
            if not is_service_due(cfg, tz, ref_utc):
                continue

            lock_client, acquired = await _acquire_redis_lock(service.id)
            if not acquired:
                continue
            try:
                result = await run_auto_generate_for_service(
                    db,
                    service,
                    cfg,
                    now_utc=ref_utc,
                    conserver_modifications=True,
                )
                executed += 1
                logger.info(
                    "Génération auto transport exécutée pour %s : %s",
                    service.nom,
                    result["summary"],
                )
            except Exception:
                await db.rollback()
                logger.exception(
                    "Échec de la génération auto transport pour le service %s",
                    service.id,
                )
            finally:
                await _release_redis_lock(lock_client, service.id)

    return executed


async def transport_scheduler_loop(stop_event: asyncio.Event) -> None:
    """Boucle asynchrone périodique vérifiant les générations transport à exécuter."""
    poll_seconds = max(10, int(settings.TRANSPORT_SCHEDULER_POLL_SECONDS))
    logger.info(
        "Planificateur auto transport démarré (intervalle %ss)", poll_seconds
    )
    while not stop_event.is_set():
        try:
            await run_due_transport_generations()
        except Exception:
            logger.exception("Erreur dans la boucle du planificateur auto transport")
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=poll_seconds)
        except TimeoutError:
            continue
    logger.info("Planificateur auto transport arrêté")

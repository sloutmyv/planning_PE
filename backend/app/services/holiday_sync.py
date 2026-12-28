"""Service de synchronisation automatique des jours fériés sur le planning."""
from collections import defaultdict
from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.assignment import Assignment
from app.models.departement import Departement
from app.models.equipe_poste import EquipePoste
from app.models.jour_ferie import JourFerie, TypeJourFerie
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.shift_type import ShiftType
from app.models.team import Team
from app.models.user import User


def is_holiday_for_date(day: date, holidays: list[JourFerie]) -> bool:
    """Indique si une date correspond à au moins un jour férié de la liste."""
    for jf in holidays:
        if jf.type == TypeJourFerie.date_annuel:
            if day.day == jf.jour and day.month == jf.mois:
                return True
        elif jf.type == TypeJourFerie.chome_specifique:
            if day == jf.date:
                return True
    return False


async def ensure_ferie_shift_type(db: AsyncSession) -> ShiftType:
    """Retourne le type d'horaire FERIE, en le créant automatiquement s'il est absent."""
    ferie_st = (
        await db.execute(select(ShiftType).where(ShiftType.code == "FERIE"))
    ).scalar_one_or_none()
    if ferie_st is None:
        ferie_st = ShiftType(
            code="FERIE",
            nom="Jour férié",
            couleur="#9CA3AF",
            utilisable_dans_roulement=False,
            categorie="repos",
            est_heure_repos=True,
        )
        db.add(ferie_st)
        await db.flush()
    return ferie_st


async def sync_holidays_for_assignments(
    db: AsyncSession,
    *,
    service_id: int | None = None,
    equipe_poste_id: int | None = None,
) -> dict[str, int]:
    """Synchronise les créneaux auto-générés (non manuels, non vacants) avec les jours fériés.

    - Pour les postes avec `appliquer_jours_feries=True` : remplace les créneaux travaillés
      tombant un jour férié (global ou du service) par `FERIE` (hors `REPOS` / `est_heure_repos`).
    - Lorsque le jour n'est plus férié ou la case est décochée : restaure les créneaux `FERIE`
      issus d'un roulement vers `plan_journalier.type_horaire_id`.

    Important : l'appelant doit effectuer `await db.flush()` après modification des jours fériés
    ou de `EquipePoste.appliquer_jours_feries` et avant d'appeler cette fonction, puis `commit()`.
    """
    ep_stmt = (
        select(EquipePoste.id, EquipePoste.appliquer_jours_feries, Departement.service_id)
        .join(Team, EquipePoste.equipe_id == Team.id)
        .join(Departement, Team.departement_id == Departement.id)
    )
    if equipe_poste_id is not None:
        ep_stmt = ep_stmt.where(EquipePoste.id == equipe_poste_id)
    elif service_id is not None:
        ep_stmt = ep_stmt.where(Departement.service_id == service_id)

    ep_rows = (await db.execute(ep_stmt)).all()
    if not ep_rows:
        return {"applied_ferie": 0, "restored": 0, "total_updated": 0}

    ep_info: dict[int, tuple[bool, int]] = {
        int(ep_id): (bool(flag), int(svc_id)) for ep_id, flag, svc_id in ep_rows
    }
    ep_ids = list(ep_info.keys())
    target_service_ids = {svc_id for _flag, svc_id in ep_info.values()}

    jf_rows = (
        await db.execute(
            select(JourFerie).where(
                or_(
                    JourFerie.service_id.is_(None),
                    JourFerie.service_id.in_(target_service_ids),
                )
            )
        )
    ).scalars().all()

    global_holidays: list[JourFerie] = []
    service_holidays: dict[int, list[JourFerie]] = defaultdict(list)
    for jf in jf_rows:
        if jf.service_id is None:
            global_holidays.append(jf)
        else:
            service_holidays[jf.service_id].append(jf)

    holidays_by_service: dict[int, list[JourFerie]] = {
        svc_id: [*global_holidays, *service_holidays.get(svc_id, [])]
        for svc_id in target_service_ids
    }

    ferie_st = (
        await db.execute(select(ShiftType).where(ShiftType.code == "FERIE"))
    ).scalar_one_or_none()

    assign_rows = (
        await db.execute(
            select(Assignment, ShiftType, PlanRoulementJournalier)
            .join(User, Assignment.user_id == User.id)
            .join(ShiftType, Assignment.type_horaire_id == ShiftType.id)
            .outerjoin(
                PlanRoulementJournalier,
                Assignment.plan_journalier_id == PlanRoulementJournalier.id,
            )
            .where(
                Assignment.equipe_poste_id.in_(ep_ids),
                Assignment.is_manual.is_(False),
                User.is_vacant_placeholder.is_(False),
            )
        )
    ).all()

    applied_ferie = 0
    restored = 0

    for assign, current_st, pj in assign_rows:
        if assign.equipe_poste_id is None:
            continue
        ep_flag, svc_id = ep_info[assign.equipe_poste_id]
        should_be_ferie = ep_flag and is_holiday_for_date(
            assign.date, holidays_by_service.get(svc_id, [])
        )

        if should_be_ferie:
            if ferie_st is not None and assign.type_horaire_id == ferie_st.id:
                continue
            if (
                current_st.code.upper() == "REPOS"
                or current_st.categorie != "travail"
                or current_st.est_heure_repos
            ):
                continue
            if ferie_st is None:
                ferie_st = await ensure_ferie_shift_type(db)
            assign.type_horaire_id = ferie_st.id
            applied_ferie += 1
        else:
            if (
                ferie_st is not None
                and assign.type_horaire_id == ferie_st.id
                and pj is not None
            ):
                assign.type_horaire_id = pj.type_horaire_id
                restored += 1

    return {
        "applied_ferie": applied_ferie,
        "restored": restored,
        "total_updated": applied_ferie + restored,
    }

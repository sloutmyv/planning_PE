"""Moteur de génération automatique de planning par équipe et demi-journée."""
import calendar
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.affectation_plan_poste import AffectationPlanPoste
from app.models.assignment import Assignment, AssignmentStatut, DemiJournee
from app.models.departement import Departement
from app.models.equipe_poste import EquipePoste
from app.models.equipe_poste_jour_ferie import EquipePosteJourFerie
from app.models.jour_ferie import JourFerie, TypeJourFerie
from app.models.plan_roulement import PlanRoulement
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.shift_type import ShiftType
from app.models.team import Team
from app.models.user import User


@dataclass(slots=True)
class TargetAssignment:
    """Créneau cible calculé avant persistance."""

    user_id: int
    equipe_id: int
    poste_id: int
    date: date
    demi_journee: DemiJournee
    type_horaire_id: int
    plan_journalier_id: int | None
    heure_debut: time | None
    heure_fin: time | None
    is_holiday: bool


def map_plan_journalier_to_demi_journee(
    heure_debut: time, heure_fin: time
) -> DemiJournee:
    """Associe un créneau horaire à sa demi-journée ('07-19' ou '19-07')."""
    if (
        heure_debut >= time(19, 0)
        or heure_debut < time(5, 0)
        or (heure_fin < heure_debut and heure_debut >= time(16, 0))
    ):
        return DemiJournee.nuit
    return DemiJournee.jour


def compute_cycle_week_and_day(
    anchor_start: date, target_day: date, duree_semaines: int
) -> tuple[int, int]:
    """Calcule (semaine [1..duree_semaines], jour ISO [1..7]) sur le cycle."""
    anchor_monday = anchor_start - timedelta(days=anchor_start.weekday())
    day_monday = target_day - timedelta(days=target_day.weekday())
    weeks_elapsed = (day_monday - anchor_monday).days // 7
    semaine = (weeks_elapsed % duree_semaines) + 1
    jour = target_day.isoweekday()
    return semaine, jour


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


def _index_plan_sequence(
    sequence: list[dict[str, Any]] | None,
) -> dict[tuple[int, int], list[int]]:
    """Indexe la séquence JSON d'un plan par (semaine, jour) -> plan_journalier_ids."""
    indexed: dict[tuple[int, int], list[int]] = {}
    for semaine_entry in sequence or []:
        if not isinstance(semaine_entry, dict):
            continue
        semaine_num = semaine_entry.get("semaine")
        if semaine_num is None:
            continue
        for jour_entry in semaine_entry.get("jours") or []:
            if not isinstance(jour_entry, dict):
                continue
            jour_num = jour_entry.get("jour")
            if jour_num is None:
                continue
            if "plan_journalier_ids" in jour_entry:
                pj_ids = [
                    int(pid)
                    for pid in (jour_entry.get("plan_journalier_ids") or [])
                    if pid is not None
                ]
            elif jour_entry.get("plan_journalier_id") is not None:
                pj_ids = [int(jour_entry["plan_journalier_id"])]
            else:
                pj_ids = []
            indexed[(int(semaine_num), int(jour_num))] = pj_ids
    return indexed


async def compute_target_assignments(
    db: AsyncSession,
    equipe_id: int,
    date_debut: date,
    date_fin: date,
    jours_feries_mode: str = "poste",
) -> tuple[dict[tuple[int, date, DemiJournee], TargetAssignment], int, list[dict[str, Any]]]:
    """Calcule l'ensemble des créneaux cibles pour une équipe et une période données."""
    team_row = (
        await db.execute(
            select(Team, Departement)
            .join(Departement, Team.departement_id == Departement.id)
            .where(Team.id == equipe_id)
        )
    ).one_or_none()
    if team_row is None:
        raise AppError(404, "Équipe introuvable", "NOT_FOUND", field="equipe_id")
    _team, dept = team_row
    service_id = dept.service_id

    equipe_postes = list(
        (
            await db.execute(
                select(EquipePoste)
                .where(EquipePoste.equipe_id == equipe_id)
                .order_by(EquipePoste.ordre.asc(), EquipePoste.id.asc())
            )
        )
        .scalars()
        .all()
    )

    if not equipe_postes:
        return {}, 0, []

    agent_rows = (
        await db.execute(
            select(AffectationAgentPoste, User)
            .join(User, AffectationAgentPoste.user_id == User.id)
            .where(
                AffectationAgentPoste.equipe_id == equipe_id,
                AffectationAgentPoste.date_debut <= date_fin,
                or_(
                    AffectationAgentPoste.date_fin.is_(None),
                    AffectationAgentPoste.date_fin >= date_debut,
                ),
            )
        )
    ).all()
    agents_by_poste: dict[int, list[tuple[AffectationAgentPoste, User]]] = {}
    for aff_agent, user in agent_rows:
        agents_by_poste.setdefault(aff_agent.poste_id, []).append((aff_agent, user))

    plan_rows = (
        await db.execute(
            select(AffectationPlanPoste, PlanRoulement)
            .join(
                PlanRoulement,
                AffectationPlanPoste.plan_roulement_id == PlanRoulement.id,
            )
            .where(
                AffectationPlanPoste.equipe_id == equipe_id,
                AffectationPlanPoste.date_debut <= date_fin,
                or_(
                    AffectationPlanPoste.date_fin.is_(None),
                    AffectationPlanPoste.date_fin >= date_debut,
                ),
            )
        )
    ).all()
    plans_by_poste: dict[int, list[tuple[AffectationPlanPoste, PlanRoulement]]] = {}
    plan_sequences: dict[int, dict[tuple[int, int], list[int]]] = {}
    referenced_pj_ids: set[int] = set()
    for aff_plan, plan in plan_rows:
        plans_by_poste.setdefault(aff_plan.poste_id, []).append((aff_plan, plan))
        if plan.id not in plan_sequences:
            seq_index = _index_plan_sequence(plan.sequence)
            plan_sequences[plan.id] = seq_index
            for pj_list in seq_index.values():
                referenced_pj_ids.update(pj_list)

    pjs_by_id: dict[int, tuple[PlanRoulementJournalier, ShiftType]] = {}
    if referenced_pj_ids:
        pj_rows = (
            await db.execute(
                select(PlanRoulementJournalier, ShiftType)
                .join(
                    ShiftType,
                    PlanRoulementJournalier.type_horaire_id == ShiftType.id,
                )
                .where(PlanRoulementJournalier.id.in_(referenced_pj_ids))
            )
        ).all()
        for pj, st in pj_rows:
            pjs_by_id[pj.id] = (pj, st)

    ferie_shift_type = (
        await db.execute(select(ShiftType).where(ShiftType.code == "FERIE"))
    ).scalar_one_or_none()

    holidays_by_ep: dict[int, list[JourFerie]] = {}
    all_service_holidays: list[JourFerie] = []
    if jours_feries_mode == "poste":
        ep_ids = [ep.id for ep in equipe_postes]
        epjf_rows = (
            await db.execute(
                select(EquipePosteJourFerie.equipe_poste_id, JourFerie)
                .join(
                    JourFerie,
                    EquipePosteJourFerie.jour_ferie_id == JourFerie.id,
                )
                .where(EquipePosteJourFerie.equipe_poste_id.in_(ep_ids))
            )
        ).all()
        for ep_id, jf in epjf_rows:
            holidays_by_ep.setdefault(ep_id, []).append(jf)
    elif jours_feries_mode == "tous":
        all_service_holidays = list(
            (
                await db.execute(
                    select(JourFerie).where(
                        or_(
                            JourFerie.service_id.is_(None),
                            JourFerie.service_id == service_id,
                        )
                    )
                )
            )
            .scalars()
            .all()
        )

    targets: dict[tuple[int, date, DemiJournee], TargetAssignment] = {}
    holidays_applied = 0
    conflicts: list[dict[str, Any]] = []
    ferie_missing_reported = False

    current_day = date_debut
    while current_day <= date_fin:
        for ep in equipe_postes:
            active_agent: User | None = None
            for aff_agent, user in agents_by_poste.get(ep.poste_id, []):
                if aff_agent.date_debut <= current_day and (
                    aff_agent.date_fin is None or aff_agent.date_fin >= current_day
                ):
                    active_agent = user
                    break
            if active_agent is None:
                continue
            if (
                active_agent.date_depart is not None
                and current_day > active_agent.date_depart
            ):
                continue

            active_plan_pair: tuple[AffectationPlanPoste, PlanRoulement] | None = None
            for aff_plan, plan in plans_by_poste.get(ep.poste_id, []):
                if aff_plan.date_debut <= current_day and (
                    aff_plan.date_fin is None or aff_plan.date_fin >= current_day
                ):
                    active_plan_pair = (aff_plan, plan)
                    break
            if active_plan_pair is None:
                continue

            aff_plan, plan = active_plan_pair
            semaine, jour_num = compute_cycle_week_and_day(
                aff_plan.date_debut, current_day, plan.duree_semaines
            )
            pj_ids = plan_sequences.get(plan.id, {}).get((semaine, jour_num), [])
            if not pj_ids:
                continue

            if jours_feries_mode == "poste":
                slot_holidays = holidays_by_ep.get(ep.id, [])
            elif jours_feries_mode == "tous":
                slot_holidays = all_service_holidays
            else:
                slot_holidays = []
            is_day_holiday = (
                is_holiday_for_date(current_day, slot_holidays)
                if slot_holidays
                else False
            )

            for pj_id in pj_ids:
                pj_pair = pjs_by_id.get(pj_id)
                if pj_pair is None:
                    continue
                pj, st = pj_pair
                demi_journee = map_plan_journalier_to_demi_journee(
                    pj.heure_debut, pj.heure_fin
                )
                key = (active_agent.id, current_day, demi_journee)
                if key in targets:
                    conflicts.append(
                        {
                            "code": "DUPLICATE_HALF_DAY",
                            "detail": (
                                f"Plusieurs créneaux sur la même demi-journée ({demi_journee.value}) "
                                f"pour {active_agent.prenom} {active_agent.nom} le {current_day.isoformat()}"
                            ),
                            "date": current_day,
                            "user_id": active_agent.id,
                            "demi_journee": demi_journee.value,
                            "poste_id": ep.poste_id,
                        }
                    )
                    continue

                is_holiday_replaced = False
                target_type_horaire_id = st.id
                if is_day_holiday and st.code != "REPOS":
                    if ferie_shift_type is not None:
                        target_type_horaire_id = ferie_shift_type.id
                        is_holiday_replaced = True
                        holidays_applied += 1
                    elif not ferie_missing_reported:
                        ferie_missing_reported = True
                        conflicts.append(
                            {
                                "code": "SHIFT_TYPE_FERIE_MISSING",
                                "detail": (
                                    "Le type d'horaire de code 'FERIE' est introuvable ; "
                                    "le créneau d'origine a été conservé."
                                ),
                                "date": current_day,
                                "user_id": active_agent.id,
                                "demi_journee": demi_journee.value,
                                "poste_id": ep.poste_id,
                            }
                        )

                targets[key] = TargetAssignment(
                    user_id=active_agent.id,
                    equipe_id=equipe_id,
                    poste_id=ep.poste_id,
                    date=current_day,
                    demi_journee=demi_journee,
                    type_horaire_id=target_type_horaire_id,
                    plan_journalier_id=pj.id,
                    heure_debut=pj.heure_debut,
                    heure_fin=pj.heure_fin,
                    is_holiday=is_holiday_replaced,
                )

        current_day += timedelta(days=1)

    return targets, holidays_applied, conflicts


async def generate_planning(
    db: AsyncSession,
    equipe_id: int,
    date_debut: date,
    date_fin: date,
    current_user: User,
    jours_feries_mode: str = "poste",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Génère les créneaux de planning pour une équipe sur [date_debut, date_fin]."""
    targets, holidays_applied, conflicts = await compute_target_assignments(
        db,
        equipe_id,
        date_debut,
        date_fin,
        jours_feries_mode=jours_feries_mode,
    )

    existing_keys: set[tuple[int, date, DemiJournee]] = set()
    if targets:
        target_user_ids = {user_id for user_id, _, _ in targets}
        existing_rows = (
            await db.execute(
                select(
                    Assignment.user_id,
                    Assignment.date,
                    Assignment.demi_journee,
                ).where(
                    Assignment.user_id.in_(target_user_ids),
                    Assignment.date >= date_debut,
                    Assignment.date <= date_fin,
                )
            )
        ).all()
        existing_keys = {(row[0], row[1], row[2]) for row in existing_rows}

    generated = 0
    skipped_existing = 0
    to_create: list[Assignment] = []

    for key, target in targets.items():
        if key in existing_keys:
            skipped_existing += 1
            conflicts.append(
                {
                    "code": "ALREADY_EXISTS",
                    "detail": (
                        f"Un créneau existe déjà le {target.date.isoformat()} "
                        f"({target.demi_journee.value}) pour l'agent #{target.user_id}"
                    ),
                    "date": target.date,
                    "user_id": target.user_id,
                    "demi_journee": target.demi_journee.value,
                    "poste_id": target.poste_id,
                }
            )
            continue

        generated += 1
        if not dry_run:
            to_create.append(
                Assignment(
                    user_id=target.user_id,
                    equipe_id=target.equipe_id,
                    poste_id=target.poste_id,
                    date=target.date,
                    demi_journee=target.demi_journee,
                    type_horaire_id=target.type_horaire_id,
                    plan_journalier_id=target.plan_journalier_id,
                    heure_debut=target.heure_debut,
                    heure_fin=target.heure_fin,
                    statut=AssignmentStatut.planifie,
                    is_manual=False,
                    created_by=current_user.id,
                )
            )

    if not dry_run and to_create:
        db.add_all(to_create)
        await db.commit()

    return {
        "equipe_id": equipe_id,
        "date_debut": date_debut,
        "date_fin": date_fin,
        "dry_run": dry_run,
        "generated": generated,
        "holidays_applied": holidays_applied,
        "skipped_existing": skipped_existing,
        "conflicts": conflicts,
    }


def _last_day_of_month(day: date) -> date:
    """Retourne le dernier jour du mois contenant `day`."""
    return date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])


async def regenerate_planning(
    db: AsyncSession,
    equipe_id: int,
    date_debut: date,
    date_fin: date | None,
    current_user: User,
    conserver_modifications: bool = True,
    jours_feries_mode: str = "poste",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Régénère le planning d'une équipe à partir de date_debut sans toucher au passé."""
    team_exists = (
        await db.execute(select(Team.id).where(Team.id == equipe_id))
    ).scalar_one_or_none()
    if team_exists is None:
        raise AppError(404, "Équipe introuvable", "NOT_FOUND", field="equipe_id")

    if date_fin is None:
        last_day = _last_day_of_month(date_debut)
        max_existing = (
            await db.execute(
                select(func.max(Assignment.date)).where(
                    Assignment.equipe_id == equipe_id,
                    Assignment.date >= date_debut,
                )
            )
        ).scalar_one_or_none()
        effective_date_fin = (
            max(max_existing, last_day) if max_existing is not None else last_day
        )
    else:
        effective_date_fin = date_fin

    if effective_date_fin < date_debut:
        raise AppError(
            422,
            "La date de fin doit être postérieure ou égale à la date de début",
            "VALIDATION_ERROR",
            field="date_fin",
        )
    if (effective_date_fin - date_debut).days > 730:
        raise AppError(
            422,
            "La période de régénération ne peut pas dépasser 730 jours",
            "VALIDATION_ERROR",
            field="date_fin",
        )

    existing_rows = list(
        (
            await db.execute(
                select(Assignment).where(
                    Assignment.equipe_id == equipe_id,
                    Assignment.date >= date_debut,
                    Assignment.date <= effective_date_fin,
                )
            )
        )
        .scalars()
        .all()
    )
    existing_by_key: dict[tuple[int, date, DemiJournee], Assignment] = {
        (a.user_id, a.date, a.demi_journee): a for a in existing_rows
    }

    targets, _raw_holidays_applied, conflicts = await compute_target_assignments(
        db,
        equipe_id,
        date_debut,
        effective_date_fin,
        jours_feries_mode=jours_feries_mode,
    )

    other_team_by_key: dict[tuple[int, date, DemiJournee], Assignment] = {}
    if targets:
        target_user_ids = {user_id for user_id, _, _ in targets}
        other_rows = (
            await db.execute(
                select(Assignment).where(
                    Assignment.user_id.in_(target_user_ids),
                    Assignment.equipe_id.is_distinct_from(equipe_id),
                    Assignment.date >= date_debut,
                    Assignment.date <= effective_date_fin,
                )
            )
        ).scalars().all()
        other_team_by_key = {
            (a.user_id, a.date, a.demi_journee): a for a in other_rows
        }

    to_create = 0
    to_update = 0
    to_delete = 0
    preserved = 0
    holidays_applied = 0
    regenerated = 0

    to_create_objs: list[Assignment] = []
    to_delete_objs: list[Assignment] = []

    for key, existing in existing_by_key.items():
        if existing.is_manual and conserver_modifications:
            preserved += 1
            continue

        target = targets.get(key)
        if target is not None:
            to_update += 1
            regenerated += 1
            if target.is_holiday:
                holidays_applied += 1
            if not dry_run:
                existing.poste_id = target.poste_id
                existing.type_horaire_id = target.type_horaire_id
                existing.plan_journalier_id = target.plan_journalier_id
                existing.heure_debut = target.heure_debut
                existing.heure_fin = target.heure_fin
                existing.statut = AssignmentStatut.planifie
                existing.is_manual = False
                existing.override_reason = None
                existing.override_by = None
                existing.updated_by = current_user.id
        else:
            to_delete += 1
            if not dry_run:
                to_delete_objs.append(existing)

    for key, target in targets.items():
        if key in existing_by_key:
            continue

        other_assign = other_team_by_key.get(key)
        if other_assign is not None:
            team_label = (
                f"l'équipe #{other_assign.equipe_id}"
                if other_assign.equipe_id is not None
                else "aucune équipe"
            )
            conflicts.append(
                {
                    "code": "OTHER_TEAM_ASSIGNMENT",
                    "detail": (
                        f"L'agent #{target.user_id} a déjà un créneau le {target.date.isoformat()} "
                        f"({target.demi_journee.value}) sur {team_label}"
                    ),
                    "date": target.date,
                    "user_id": target.user_id,
                    "demi_journee": target.demi_journee.value,
                    "poste_id": target.poste_id,
                }
            )
            continue

        to_create += 1
        regenerated += 1
        if target.is_holiday:
            holidays_applied += 1
        if not dry_run:
            to_create_objs.append(
                Assignment(
                    user_id=target.user_id,
                    equipe_id=target.equipe_id,
                    poste_id=target.poste_id,
                    date=target.date,
                    demi_journee=target.demi_journee,
                    type_horaire_id=target.type_horaire_id,
                    plan_journalier_id=target.plan_journalier_id,
                    heure_debut=target.heure_debut,
                    heure_fin=target.heure_fin,
                    statut=AssignmentStatut.planifie,
                    is_manual=False,
                    created_by=current_user.id,
                )
            )

    if not dry_run:
        for obj in to_delete_objs:
            await db.delete(obj)
        if to_create_objs:
            db.add_all(to_create_objs)
        if to_delete_objs or to_create_objs or to_update > 0:
            await db.commit()

    return {
        "equipe_id": equipe_id,
        "date_debut": date_debut,
        "date_fin": effective_date_fin,
        "conserver_modifications": conserver_modifications,
        "jours_feries_mode": jours_feries_mode,
        "dry_run": dry_run,
        "to_create": to_create,
        "to_update": to_update,
        "to_delete": to_delete,
        "preserved": preserved,
        "holidays_applied": holidays_applied,
        "regenerated": regenerated,
        "conflicts": conflicts,
    }

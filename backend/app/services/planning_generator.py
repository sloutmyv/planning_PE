"""Moteur de génération automatique de planning par équipe et demi-journée."""
import calendar
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.affectation_plan_poste import AffectationPlanPoste
from app.models.assignment import Assignment, AssignmentStatut, DemiJournee
from app.models.departement import Departement
from app.models.equipe_poste import EquipePoste
from app.models.jour_ferie import JourFerie
from app.models.plan_roulement import PlanRoulement
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.shift_type import ShiftType
from app.models.team import Team
from app.models.user import User
from app.services.holiday_sync import ensure_ferie_shift_type, is_holiday_for_date


SlotKey = tuple[int, int | None, int | None, date, DemiJournee]


def _slot_key(
    user_id: int,
    is_vacant: bool,
    equipe_id: int | None,
    equipe_poste_id: int | None,
    day: date,
    dj: DemiJournee,
) -> SlotKey:
    """Construit la clé de déduplication d'un créneau (isolée par instance equipe_poste pour Poste Vacant)."""
    if is_vacant:
        return (user_id, equipe_id, equipe_poste_id, day, dj)
    return (user_id, None, None, day, dj)


@dataclass(slots=True)
class TargetAssignment:
    """Créneau cible calculé avant persistance."""

    user_id: int
    equipe_id: int
    equipe_poste_id: int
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
    dry_run: bool = False,
) -> tuple[dict[SlotKey, TargetAssignment], int, list[dict[str, Any]]]:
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
    agents_by_ep: dict[int, list[tuple[AffectationAgentPoste, User]]] = {}
    for aff_agent, user in agent_rows:
        agents_by_ep.setdefault(aff_agent.equipe_poste_id, []).append((aff_agent, user))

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
    plans_by_ep: dict[int, list[tuple[AffectationPlanPoste, PlanRoulement]]] = {}
    plan_sequences: dict[int, dict[tuple[int, int], list[int]]] = {}
    referenced_pj_ids: set[int] = set()
    for aff_plan, plan in plan_rows:
        plans_by_ep.setdefault(aff_plan.equipe_poste_id, []).append((aff_plan, plan))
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
    pv_rows = (
        await db.execute(
            select(ShiftType).where(ShiftType.code.in_(["PV", "VACANT"]))
        )
    ).scalars().all()
    pv_by_code = {st.code: st for st in pv_rows}
    pv_shift_type = pv_by_code.get("PV") or pv_by_code.get("VACANT")

    all_service_holidays: list[JourFerie] = []
    if jours_feries_mode in ("poste", "tous"):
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

    targets: dict[SlotKey, TargetAssignment] = {}
    holidays_applied = 0
    conflicts: list[dict[str, Any]] = []
    pv_missing_reported = False

    current_day = date_debut
    while current_day <= date_fin:
        for ep in equipe_postes:
            active_agent: User | None = None
            for aff_agent, user in agents_by_ep.get(ep.id, []):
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
            for aff_plan, plan in plans_by_ep.get(ep.id, []):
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
                slot_holidays = (
                    all_service_holidays if ep.appliquer_jours_feries else []
                )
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
                key = _slot_key(
                    active_agent.id,
                    active_agent.is_vacant_placeholder,
                    equipe_id,
                    ep.id,
                    current_day,
                    demi_journee,
                )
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
                if active_agent.is_vacant_placeholder:
                    if pv_shift_type is not None:
                        target_type_horaire_id = pv_shift_type.id
                    elif not pv_missing_reported:
                        pv_missing_reported = True
                        conflicts.append(
                            {
                                "code": "SHIFT_TYPE_PV_MISSING",
                                "detail": (
                                    "Le type d'horaire de code 'PV' ou 'VACANT' est introuvable ; "
                                    "le créneau d'origine a été conservé."
                                ),
                                "date": current_day,
                                "user_id": active_agent.id,
                                "demi_journee": demi_journee.value,
                                "poste_id": ep.poste_id,
                            }
                        )
                elif (
                    is_day_holiday
                    and st.categorie == "travail"
                    and st.code.upper() != "REPOS"
                    and not st.est_heure_repos
                ):
                    if ferie_shift_type is None and not dry_run:
                        ferie_shift_type = await ensure_ferie_shift_type(db)
                    if ferie_shift_type is not None:
                        target_type_horaire_id = ferie_shift_type.id
                    is_holiday_replaced = True
                    holidays_applied += 1

                targets[key] = TargetAssignment(
                    user_id=active_agent.id,
                    equipe_id=equipe_id,
                    equipe_poste_id=ep.id,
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


async def _load_teams_by_id(
    db: AsyncSession, equipe_ids: list[int]
) -> tuple[list[int], dict[int, Team]]:
    """Valide, déduplique et charge les équipes demandées en conservant l'ordre."""
    if not equipe_ids:
        raise AppError(
            422,
            "Veuillez sélectionner au moins une équipe",
            "VALIDATION_ERROR",
            field="equipe_ids",
        )
    ordered_ids = list(dict.fromkeys(equipe_ids))
    teams = (
        await db.execute(select(Team).where(Team.id.in_(ordered_ids)))
    ).scalars().all()
    teams_by_id = {team.id: team for team in teams}
    for eq_id in ordered_ids:
        if eq_id not in teams_by_id:
            raise AppError(404, "Équipe introuvable", "NOT_FOUND", field="equipe_id")
    return ordered_ids, teams_by_id


async def generate_planning_multi(
    db: AsyncSession,
    equipe_ids: list[int],
    date_debut: date,
    date_fin: date,
    current_user: User,
    jours_feries_mode: str = "poste",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Génère les créneaux de planning pour plusieurs équipes sur [date_debut, date_fin]."""
    ordered_equipe_ids, teams_by_id = await _load_teams_by_id(db, equipe_ids)

    if date_fin < date_debut:
        raise AppError(
            422,
            "La date de fin doit être postérieure ou égale à la date de début",
            "VALIDATION_ERROR",
            field="date_fin",
        )
    if (date_fin - date_debut).days > 730:
        raise AppError(
            422,
            "La période de génération ne peut pas dépasser 730 jours",
            "VALIDATION_ERROR",
            field="date_fin",
        )

    planned_keys: set[SlotKey] = set()
    to_create: list[Assignment] = []
    all_conflicts: list[dict[str, Any]] = []
    per_team: list[dict[str, Any]] = []

    total_generated = 0
    total_holidays_applied = 0
    total_skipped_existing = 0

    for eq_id in ordered_equipe_ids:
        targets, team_holidays_applied, raw_conflicts = await compute_target_assignments(
            db,
            eq_id,
            date_debut,
            date_fin,
            jours_feries_mode=jours_feries_mode,
            dry_run=dry_run,
        )
        team_conflicts = [{**c, "equipe_id": eq_id} for c in raw_conflicts]

        existing_keys: set[SlotKey] = set()
        user_names_by_id: dict[int, str] = {}
        if targets:
            target_user_ids = {target.user_id for target in targets.values()}
            user_rows = (
                await db.execute(
                    select(User.id, User.prenom, User.nom).where(
                        User.id.in_(target_user_ids)
                    )
                )
            ).all()
            user_names_by_id = {
                uid: f"{prenom} {nom}" for uid, prenom, nom in user_rows
            }
            existing_rows = (
                await db.execute(
                    select(
                        Assignment.user_id,
                        User.is_vacant_placeholder,
                        Assignment.equipe_id,
                        Assignment.equipe_poste_id,
                        Assignment.date,
                        Assignment.demi_journee,
                    )
                    .join(User, Assignment.user_id == User.id)
                    .where(
                        Assignment.user_id.in_(target_user_ids),
                        Assignment.date >= date_debut,
                        Assignment.date <= date_fin,
                    )
                )
            ).all()
            existing_keys = {
                _slot_key(uid, is_vac, assign_eq_id, assign_ep_id, d, dj)
                for uid, is_vac, assign_eq_id, assign_ep_id, d, dj in existing_rows
            }

        team_generated = 0
        team_skipped = 0

        for key, target in targets.items():
            if key in existing_keys or key in planned_keys:
                team_skipped += 1
                user_label = user_names_by_id.get(
                    target.user_id, f"l'agent #{target.user_id}"
                )
                team_conflicts.append(
                    {
                        "code": "ALREADY_EXISTS",
                        "detail": (
                            f"Un créneau existe déjà le {target.date.isoformat()} "
                            f"({target.demi_journee.value}) pour {user_label}"
                        ),
                        "date": target.date,
                        "user_id": target.user_id,
                        "demi_journee": target.demi_journee.value,
                        "poste_id": target.poste_id,
                        "equipe_id": eq_id,
                    }
                )
                continue

            planned_keys.add(key)
            team_generated += 1
            if not dry_run:
                to_create.append(
                    Assignment(
                        user_id=target.user_id,
                        equipe_id=target.equipe_id,
                        equipe_poste_id=target.equipe_poste_id,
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

        total_generated += team_generated
        total_holidays_applied += team_holidays_applied
        total_skipped_existing += team_skipped
        all_conflicts.extend(team_conflicts)
        per_team.append(
            {
                "equipe_id": eq_id,
                "equipe_nom": teams_by_id[eq_id].nom,
                "generated": team_generated,
                "holidays_applied": team_holidays_applied,
                "skipped_existing": team_skipped,
                "conflicts_count": len(team_conflicts),
            }
        )

    if not dry_run and to_create:
        db.add_all(to_create)
        await db.commit()

    return {
        "equipe_id": ordered_equipe_ids[0] if len(ordered_equipe_ids) == 1 else None,
        "equipe_ids": ordered_equipe_ids,
        "date_debut": date_debut,
        "date_fin": date_fin,
        "dry_run": dry_run,
        "generated": total_generated,
        "holidays_applied": total_holidays_applied,
        "skipped_existing": total_skipped_existing,
        "conflicts": all_conflicts,
        "per_team": per_team,
    }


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
    return await generate_planning_multi(
        db=db,
        equipe_ids=[equipe_id],
        date_debut=date_debut,
        date_fin=date_fin,
        current_user=current_user,
        jours_feries_mode=jours_feries_mode,
        dry_run=dry_run,
    )


def _last_day_of_month(day: date) -> date:
    """Retourne le dernier jour du mois contenant `day`."""
    return date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])


@dataclass(slots=True)
class _TeamRegenPass1:
    """État intermédiaire d'une équipe après la passe 1 de régénération."""

    equipe_id: int
    equipe_nom: str
    date_fin: date
    existing_by_key: dict[SlotKey, list[Assignment]]
    targets: dict[SlotKey, TargetAssignment]
    conflicts: list[dict[str, Any]]
    to_update: int
    to_delete: int
    preserved: int
    holidays_applied: int
    regenerated: int


async def regenerate_planning_multi(
    db: AsyncSession,
    equipe_ids: list[int],
    date_debut: date,
    date_fin: date | None,
    current_user: User,
    conserver_modifications: bool = True,
    jours_feries_mode: str = "poste",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Régénère le planning de plusieurs équipes en 2 passes atomiques sans toucher au passé."""
    ordered_equipe_ids, teams_by_id = await _load_teams_by_id(db, equipe_ids)

    effective_date_fin_by_team: dict[int, date] = {}
    for eq_id in ordered_equipe_ids:
        if date_fin is None:
            last_day = _last_day_of_month(date_debut)
            max_existing = (
                await db.execute(
                    select(func.max(Assignment.date)).where(
                        Assignment.equipe_id == eq_id,
                        Assignment.date >= date_debut,
                    )
                )
            ).scalar_one_or_none()
            team_date_fin = (
                max(max_existing, last_day) if max_existing is not None else last_day
            )
        else:
            team_date_fin = date_fin

        if team_date_fin < date_debut:
            raise AppError(
                422,
                "La date de fin doit être postérieure ou égale à la date de début",
                "VALIDATION_ERROR",
                field="date_fin",
            )
        if (team_date_fin - date_debut).days > 730:
            raise AppError(
                422,
                "La période de régénération ne peut pas dépasser 730 jours",
                "VALIDATION_ERROR",
                field="date_fin",
            )
        effective_date_fin_by_team[eq_id] = team_date_fin

    batch_deleted_keys: set[SlotKey] = set()
    batch_kept_keys: set[SlotKey] = set()
    all_delete_objs: list[Assignment] = []
    all_updates: list[tuple[Assignment, TargetAssignment]] = []
    pass1_states: list[_TeamRegenPass1] = []

    # Passe 1 : inventaire des lignes existantes (conservées, mises à jour, supprimées)
    for eq_id in ordered_equipe_ids:
        team_date_fin = effective_date_fin_by_team[eq_id]
        existing_rows = (
            await db.execute(
                select(Assignment, User.is_vacant_placeholder)
                .join(User, Assignment.user_id == User.id)
                .where(
                    Assignment.equipe_id == eq_id,
                    Assignment.date >= date_debut,
                    Assignment.date <= team_date_fin,
                )
                .order_by(
                    Assignment.date.asc(),
                    Assignment.demi_journee.asc(),
                    Assignment.heure_debut.asc().nulls_first(),
                    Assignment.id.asc(),
                )
            )
        ).all()
        existing_by_key: dict[SlotKey, list[Assignment]] = {}
        for a, is_vac in existing_rows:
            existing_by_key.setdefault(
                _slot_key(
                    a.user_id, is_vac, a.equipe_id, a.equipe_poste_id, a.date, a.demi_journee
                ),
                [],
            ).append(a)

        targets, _raw_holidays_applied, raw_conflicts = await compute_target_assignments(
            db,
            eq_id,
            date_debut,
            team_date_fin,
            jours_feries_mode=jours_feries_mode,
            dry_run=dry_run,
        )
        team_conflicts = [{**c, "equipe_id": eq_id} for c in raw_conflicts]

        team_to_update = 0
        team_to_delete = 0
        team_preserved = 0
        team_holidays_applied = 0
        team_regenerated = 0

        for key, rows in existing_by_key.items():
            manual_rows = [r for r in rows if r.is_manual]
            auto_rows = [r for r in rows if not r.is_manual]
            if conserver_modifications and manual_rows:
                team_preserved += len(manual_rows)
                batch_kept_keys.add(key)
                if auto_rows:
                    team_to_delete += len(auto_rows)
                    if not dry_run:
                        all_delete_objs.extend(auto_rows)
                continue

            target = targets.get(key)
            if target is not None:
                team_to_update += 1
                team_regenerated += 1
                if target.is_holiday:
                    team_holidays_applied += 1
                batch_kept_keys.add(key)
                if not dry_run:
                    all_updates.append((rows[0], target))
                if len(rows) > 1:
                    team_to_delete += len(rows) - 1
                    if not dry_run:
                        all_delete_objs.extend(rows[1:])
            else:
                team_to_delete += len(rows)
                batch_deleted_keys.add(key)
                if not dry_run:
                    all_delete_objs.extend(rows)

        pass1_states.append(
            _TeamRegenPass1(
                equipe_id=eq_id,
                equipe_nom=teams_by_id[eq_id].nom,
                date_fin=team_date_fin,
                existing_by_key=existing_by_key,
                targets=targets,
                conflicts=team_conflicts,
                to_update=team_to_update,
                to_delete=team_to_delete,
                preserved=team_preserved,
                holidays_applied=team_holidays_applied,
                regenerated=team_regenerated,
            )
        )

    # Passe 2 : créations et détection des conflits inter-équipes en tenant compte des suppressions du lot
    batch_claimed_keys: dict[SlotKey, int] = {}
    all_create_objs: list[Assignment] = []
    all_conflicts: list[dict[str, Any]] = []
    per_team: list[dict[str, Any]] = []

    total_to_create = 0
    total_to_update = 0
    total_to_delete = 0
    total_preserved = 0
    total_holidays_applied = 0
    total_regenerated = 0

    for state in pass1_states:
        eq_id = state.equipe_id
        other_team_by_key: dict[SlotKey, Assignment] = {}
        user_names_by_id: dict[int, str] = {}
        other_team_names_by_id: dict[int, str] = {
            tid: t.nom for tid, t in teams_by_id.items()
        }
        new_target_user_ids = {
            target.user_id
            for key, target in state.targets.items()
            if key not in state.existing_by_key
        }
        if new_target_user_ids:
            user_rows = (
                await db.execute(
                    select(User.id, User.prenom, User.nom).where(
                        User.id.in_(new_target_user_ids)
                    )
                )
            ).all()
            user_names_by_id = {
                uid: f"{prenom} {nom}" for uid, prenom, nom in user_rows
            }
            other_rows = (
                await db.execute(
                    select(Assignment, User.is_vacant_placeholder)
                    .join(User, Assignment.user_id == User.id)
                    .where(
                        Assignment.user_id.in_(new_target_user_ids),
                        Assignment.equipe_id.is_distinct_from(eq_id),
                        Assignment.date >= date_debut,
                        Assignment.date <= state.date_fin,
                    )
                )
            ).all()
            other_team_by_key = {
                _slot_key(
                    a.user_id, is_vac, a.equipe_id, a.equipe_poste_id, a.date, a.demi_journee
                ): a
                for a, is_vac in other_rows
            }
            missing_team_ids = {
                a.equipe_id
                for a, _is_vac in other_rows
                if a.equipe_id is not None and a.equipe_id not in other_team_names_by_id
            }
            if missing_team_ids:
                extra_teams = (
                    await db.execute(
                        select(Team.id, Team.nom).where(Team.id.in_(missing_team_ids))
                    )
                ).all()
                for tid, tnom in extra_teams:
                    other_team_names_by_id[tid] = tnom

        team_to_create = 0
        team_holidays_applied = state.holidays_applied
        team_regenerated = state.regenerated

        for key, target in state.targets.items():
            if key in state.existing_by_key:
                continue

            claiming_eq_id = batch_claimed_keys.get(key)
            other_assign = other_team_by_key.get(key)
            user_label = user_names_by_id.get(
                target.user_id, f"L'agent #{target.user_id}"
            )

            if claiming_eq_id is not None:
                claiming_nom = other_team_names_by_id.get(
                    claiming_eq_id, f"#{claiming_eq_id}"
                )
                state.conflicts.append(
                    {
                        "code": "OTHER_TEAM_ASSIGNMENT",
                        "detail": (
                            f"{user_label} a déjà un créneau le {target.date.isoformat()} "
                            f"({target.demi_journee.value}) sur l'équipe « {claiming_nom} »"
                        ),
                        "date": target.date,
                        "user_id": target.user_id,
                        "demi_journee": target.demi_journee.value,
                        "poste_id": target.poste_id,
                        "equipe_id": eq_id,
                    }
                )
                continue

            if other_assign is not None and key not in batch_deleted_keys:
                if other_assign.equipe_id is not None:
                    other_team_nom = other_team_names_by_id.get(
                        other_assign.equipe_id, f"#{other_assign.equipe_id}"
                    )
                    team_label = f"l'équipe « {other_team_nom} »"
                    advice = " (sélectionnez aussi cette équipe en régénération ou effacez son planning sur la période)"
                else:
                    team_label = "aucune équipe"
                    advice = ""
                state.conflicts.append(
                    {
                        "code": "OTHER_TEAM_ASSIGNMENT",
                        "detail": (
                            f"{user_label} a déjà un créneau le {target.date.isoformat()} "
                            f"({target.demi_journee.value}) sur {team_label}{advice}"
                        ),
                        "date": target.date,
                        "user_id": target.user_id,
                        "demi_journee": target.demi_journee.value,
                        "poste_id": target.poste_id,
                        "equipe_id": eq_id,
                    }
                )
                continue

            if key in batch_kept_keys:
                state.conflicts.append(
                    {
                        "code": "OTHER_TEAM_ASSIGNMENT",
                        "detail": (
                            f"{user_label} a déjà un créneau le {target.date.isoformat()} "
                            f"({target.demi_journee.value}) sur une autre équipe du lot"
                        ),
                        "date": target.date,
                        "user_id": target.user_id,
                        "demi_journee": target.demi_journee.value,
                        "poste_id": target.poste_id,
                        "equipe_id": eq_id,
                    }
                )
                continue

            batch_claimed_keys[key] = eq_id
            team_to_create += 1
            team_regenerated += 1
            if target.is_holiday:
                team_holidays_applied += 1
            if not dry_run:
                all_create_objs.append(
                    Assignment(
                        user_id=target.user_id,
                        equipe_id=target.equipe_id,
                        equipe_poste_id=target.equipe_poste_id,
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

        total_to_create += team_to_create
        total_to_update += state.to_update
        total_to_delete += state.to_delete
        total_preserved += state.preserved
        total_holidays_applied += team_holidays_applied
        total_regenerated += team_regenerated
        all_conflicts.extend(state.conflicts)

        per_team.append(
            {
                "equipe_id": eq_id,
                "equipe_nom": state.equipe_nom,
                "date_fin": state.date_fin,
                "to_create": team_to_create,
                "to_update": state.to_update,
                "to_delete": state.to_delete,
                "preserved": state.preserved,
                "holidays_applied": team_holidays_applied,
                "regenerated": team_regenerated,
                "conflicts_count": len(state.conflicts),
            }
        )

    if not dry_run:
        if all_delete_objs:
            for obj in all_delete_objs:
                await db.delete(obj)
            await db.flush()
        for existing, target in all_updates:
            existing.equipe_poste_id = target.equipe_poste_id
            existing.poste_id = target.poste_id
            existing.type_horaire_id = target.type_horaire_id
            existing.plan_journalier_id = target.plan_journalier_id
            existing.heure_debut = target.heure_debut
            existing.heure_fin = target.heure_fin
            existing.statut = AssignmentStatut.planifie
            existing.is_manual = False
            existing.description = None
            existing.override_reason = None
            existing.override_by = None
            existing.updated_by = current_user.id
        if all_create_objs:
            db.add_all(all_create_objs)
        if all_delete_objs or all_create_objs or all_updates:
            await db.commit()

    return {
        "equipe_id": ordered_equipe_ids[0] if len(ordered_equipe_ids) == 1 else None,
        "equipe_ids": ordered_equipe_ids,
        "date_debut": date_debut,
        "date_fin": max(effective_date_fin_by_team.values()),
        "conserver_modifications": conserver_modifications,
        "jours_feries_mode": jours_feries_mode,
        "dry_run": dry_run,
        "to_create": total_to_create,
        "to_update": total_to_update,
        "to_delete": total_to_delete,
        "preserved": total_preserved,
        "holidays_applied": total_holidays_applied,
        "regenerated": total_regenerated,
        "conflicts": all_conflicts,
        "per_team": per_team,
    }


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
    return await regenerate_planning_multi(
        db=db,
        equipe_ids=[equipe_id],
        date_debut=date_debut,
        date_fin=date_fin,
        current_user=current_user,
        conserver_modifications=conserver_modifications,
        jours_feries_mode=jours_feries_mode,
        dry_run=dry_run,
    )


async def clear_planning_multi(
    db: AsyncSession,
    equipe_ids: list[int],
    date_debut: date,
    date_fin: date,
    conserver_modifications: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Efface (ou simule avec dry_run=True) les créneaux d'une ou plusieurs équipes entre deux dates."""
    ordered_equipe_ids, teams_by_id = await _load_teams_by_id(db, equipe_ids)

    if date_fin < date_debut:
        raise AppError(
            422,
            "La date de fin doit être postérieure ou égale à la date de début",
            "VALIDATION_ERROR",
            field="date_fin",
        )
    if (date_fin - date_debut).days > 730:
        raise AppError(
            422,
            "La période d'effacement ne peut pas dépasser 730 jours",
            "VALIDATION_ERROR",
            field="date_fin",
        )

    total_deleted = 0
    total_preserved = 0
    per_team: list[dict[str, Any]] = []

    for eq_id in ordered_equipe_ids:
        base_filters = [
            Assignment.equipe_id == eq_id,
            Assignment.date >= date_debut,
            Assignment.date <= date_fin,
        ]
        if conserver_modifications:
            team_deleted = int(
                (
                    await db.execute(
                        select(func.count(Assignment.id)).where(
                            *base_filters,
                            Assignment.is_manual.is_(False),
                        )
                    )
                ).scalar_one()
            )
            team_preserved = int(
                (
                    await db.execute(
                        select(func.count(Assignment.id)).where(
                            *base_filters,
                            Assignment.is_manual.is_(True),
                        )
                    )
                ).scalar_one()
            )
            if not dry_run and team_deleted > 0:
                await db.execute(
                    delete(Assignment).where(
                        *base_filters,
                        Assignment.is_manual.is_(False),
                    )
                )
        else:
            team_deleted = int(
                (
                    await db.execute(
                        select(func.count(Assignment.id)).where(*base_filters)
                    )
                ).scalar_one()
            )
            team_preserved = 0
            if not dry_run and team_deleted > 0:
                await db.execute(delete(Assignment).where(*base_filters))

        total_deleted += team_deleted
        total_preserved += team_preserved
        per_team.append(
            {
                "equipe_id": eq_id,
                "equipe_nom": teams_by_id[eq_id].nom,
                "deleted": team_deleted,
                "preserved": team_preserved,
            }
        )

    if not dry_run and total_deleted > 0:
        await db.commit()

    return {
        "equipe_id": ordered_equipe_ids[0] if len(ordered_equipe_ids) == 1 else None,
        "equipe_ids": ordered_equipe_ids,
        "date_debut": date_debut,
        "date_fin": date_fin,
        "conserver_modifications": conserver_modifications,
        "dry_run": dry_run,
        "deleted": total_deleted,
        "preserved": total_preserved,
        "per_team": per_team,
    }

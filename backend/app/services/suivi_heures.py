"""Service de calcul des compteurs d'heures et heures supplémentaires (Bloc 5.1)."""
from collections import defaultdict
from datetime import date
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import AppError
from app.models.assignment import Assignment, AssignmentStatut
from app.models.departement import Departement
from app.models.plan_roulement_journalier import PlanRoulementJournalier
from app.models.service import Service
from app.models.shift_type import ShiftType
from app.models.team import Team
from app.models.user import User, UserRole
from app.services.time_utils import compute_assignment_work_and_pause_minutes

_MAX_PERIODE_DAYS = 366
_MAX_SEUIL_HEBDO_HEURES = 80.0


def _minutes_to_hours(minutes: int) -> float:
    return round(minutes / 60, 2)


def _empty_suivi_response(
    start_date: date,
    end_date: date,
    seuil: float,
) -> dict[str, Any]:
    return {
        "periode": {"start": start_date, "end": end_date},
        "seuil_hebdo_heures": float(seuil),
        "agents": [],
        "par_equipe": [],
        "par_type_horaire": [],
        "totaux": {
            "nb_agents": 0,
            "heures_travaillees": 0.0,
            "heures_repos": 0.0,
            "total_heures": 0.0,
            "hs_saisies": 0.0,
            "hs_depassement_hebdo": 0.0,
            "hs_total": 0.0,
        },
    }


async def _resolve_rbac_scope(
    db: AsyncSession,
    current_user: User,
    *,
    service_id: int | None,
    departement_id: int | None,
    equipe_id: int | None,
    user_id: int | None,
) -> tuple[bool, set[int] | None, int | None]:
    """Vérifie le RBAC sur les filtres et retourne (is_empty, allowed_team_ids, scoped_service_id)."""
    if current_user.role == UserRole.admin:
        return False, None, None

    if current_user.role == UserRole.agent:
        if user_id is not None and user_id != current_user.id:
            raise AppError(
                403,
                "Accès limité à vos propres compteurs d'heures",
                "ACCESS_DENIED",
                field="user_id",
            )
        if service_id is not None and service_id != current_user.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
                field="service_id",
            )
        if departement_id is not None and departement_id != current_user.departement_id:
            raise AppError(
                403,
                "Accès limité à votre département de rattachement",
                "ACCESS_DENIED",
                field="departement_id",
            )
        if equipe_id is not None and equipe_id != current_user.equipe_id:
            raise AppError(
                403,
                "Accès limité à votre équipe de rattachement",
                "TEAM_ACCESS_DENIED",
                field="equipe_id",
            )
        return False, None, None

    if current_user.role == UserRole.cadre:
        if current_user.service_id is None:
            if (
                service_id is not None
                or departement_id is not None
                or equipe_id is not None
                or user_id is not None
            ):
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                )
            return True, None, None

        if service_id is not None and service_id != current_user.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
                field="service_id",
            )
        if departement_id is not None:
            dept = await db.get(Departement, departement_id)
            if dept is not None and dept.service_id != current_user.service_id:
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="departement_id",
                )
        if equipe_id is not None:
            team_row = (
                await db.execute(
                    select(Team, Departement)
                    .join(Departement, Team.departement_id == Departement.id)
                    .where(Team.id == equipe_id)
                )
            ).one_or_none()
            if team_row is not None and team_row[1].service_id != current_user.service_id:
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="equipe_id",
                )
        if user_id is not None:
            target_user = await db.get(User, user_id)
            if target_user is not None and target_user.service_id != current_user.service_id:
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="user_id",
                )
        return False, None, current_user.service_id

    # UserRole.manager
    team_conds = [Team.manager_id == current_user.id]
    if current_user.equipe_id is not None:
        team_conds.append(Team.id == current_user.equipe_id)
    manager_team_rows = (
        await db.execute(
            select(Team, Departement)
            .join(Departement, Team.departement_id == Departement.id)
            .where(or_(*team_conds))
        )
    ).all()
    allowed_team_ids = {t.id for t, _d in manager_team_rows}
    allowed_dept_ids = {d.id for _t, d in manager_team_rows}
    allowed_service_ids = {d.service_id for _t, d in manager_team_rows}

    if service_id is not None and service_id not in allowed_service_ids:
        raise AppError(
            403,
            "Accès limité à vos équipes",
            "SERVICE_ACCESS_DENIED",
            field="service_id",
        )
    if departement_id is not None and departement_id not in allowed_dept_ids:
        raise AppError(
            403,
            "Accès limité à vos équipes",
            "ACCESS_DENIED",
            field="departement_id",
        )
    if equipe_id is not None and equipe_id not in allowed_team_ids:
        raise AppError(
            403,
            "Accès limité à vos équipes",
            "TEAM_ACCESS_DENIED",
            field="equipe_id",
        )
    if user_id is not None:
        target_user = await db.get(User, user_id)
        if not allowed_team_ids or (
            target_user is not None and target_user.equipe_id not in allowed_team_ids
        ):
            raise AppError(
                403,
                "Accès limité à vos équipes",
                "ACCESS_DENIED",
                field="user_id",
            )

    if not allowed_team_ids:
        return True, set(), None
    return False, allowed_team_ids, None


async def compute_suivi_heures(
    db: AsyncSession,
    current_user: User,
    *,
    start_date: date,
    end_date: date,
    service_id: int | None = None,
    departement_id: int | None = None,
    equipe_id: int | None = None,
    user_id: int | None = None,
    type_horaire_id: int | None = None,
    seuil_hebdo_heures: float | None = None,
) -> dict[str, Any]:
    """Calcule les compteurs d'heures par agent, par équipe et par type horaire sur une période."""
    if end_date < start_date:
        raise AppError(
            422,
            "La date de fin doit être postérieure ou égale à la date de début",
            "VALIDATION_ERROR",
            field="end_date",
        )
    if (end_date - start_date).days > _MAX_PERIODE_DAYS:
        raise AppError(
            422,
            f"La période ne peut pas dépasser {_MAX_PERIODE_DAYS} jours",
            "VALIDATION_ERROR",
            field="end_date",
        )

    seuil = (
        settings.SEUIL_HEBDO_HS_HEURES
        if seuil_hebdo_heures is None
        else seuil_hebdo_heures
    )
    if not (0 < seuil <= _MAX_SEUIL_HEBDO_HEURES):
        raise AppError(
            422,
            f"Le seuil hebdomadaire doit être compris entre 0 exclu et {_MAX_SEUIL_HEBDO_HEURES} heures",
            "VALIDATION_ERROR",
            field="seuil_hebdo_heures",
        )

    is_empty, allowed_team_ids, scoped_service_id = await _resolve_rbac_scope(
        db,
        current_user,
        service_id=service_id,
        departement_id=departement_id,
        equipe_id=equipe_id,
        user_id=user_id,
    )
    if is_empty:
        return _empty_suivi_response(start_date, end_date, seuil)

    stmt = (
        select(
            Assignment,
            User,
            ShiftType,
            PlanRoulementJournalier,
            Team,
            Departement,
            Service,
        )
        .join(User, Assignment.user_id == User.id)
        .join(ShiftType, Assignment.type_horaire_id == ShiftType.id)
        .outerjoin(
            PlanRoulementJournalier,
            Assignment.plan_journalier_id == PlanRoulementJournalier.id,
        )
        .outerjoin(Team, Team.id == User.equipe_id)
        .outerjoin(
            Departement,
            Departement.id == func.coalesce(User.departement_id, Team.departement_id),
        )
        .outerjoin(
            Service,
            Service.id == func.coalesce(User.service_id, Departement.service_id),
        )
        .where(
            Assignment.date >= start_date,
            Assignment.date <= end_date,
            Assignment.statut.notin_(
                [AssignmentStatut.annule, AssignmentStatut.absent]
            ),
            User.is_vacant_placeholder.is_(False),
        )
    )

    if current_user.role == UserRole.agent:
        stmt = stmt.where(User.id == current_user.id)
    elif current_user.role == UserRole.cadre:
        stmt = stmt.where(Service.id == scoped_service_id)
    elif current_user.role == UserRole.manager:
        assert allowed_team_ids is not None
        stmt = stmt.where(User.equipe_id.in_(allowed_team_ids))

    if service_id is not None:
        stmt = stmt.where(Service.id == service_id)
    if departement_id is not None:
        stmt = stmt.where(Departement.id == departement_id)
    if equipe_id is not None:
        stmt = stmt.where(User.equipe_id == equipe_id)
    if user_id is not None:
        stmt = stmt.where(User.id == user_id)
    if type_horaire_id is not None:
        stmt = stmt.where(Assignment.type_horaire_id == type_horaire_id)

    rows = (await db.execute(stmt)).all()
    if not rows:
        return _empty_suivi_response(start_date, end_date, seuil)

    agents_acc: dict[int, dict[str, Any]] = {}
    global_type_meta: dict[int, ShiftType] = {}
    global_type_minutes: dict[int, int] = defaultdict(int)
    global_type_creneaux: dict[int, int] = defaultdict(int)
    global_type_agent_dates: dict[int, set[tuple[int, date]]] = defaultdict(set)

    for assign, user, st, plan_j, team, dept, svc in rows:
        eff_min, _pause_min = compute_assignment_work_and_pause_minutes(
            assign.date,
            assign.demi_journee,
            assign.heure_debut,
            assign.heure_fin,
            plan_j,
            est_heure_repos=False,
        )

        acc = agents_acc.get(user.id)
        if acc is None:
            acc = {
                "user": user,
                "service_id": svc.id if svc is not None else user.service_id,
                "service_nom": svc.nom if svc is not None else None,
                "departement_id": dept.id if dept is not None else user.departement_id,
                "departement_nom": dept.nom if dept is not None else None,
                "equipe_id": team.id if team is not None else user.equipe_id,
                "equipe_nom": team.nom if team is not None else None,
                "worked_min": 0,
                "rest_min": 0,
                "worked_dates": set(),
                "weeks": defaultdict(lambda: {"eff_min": 0, "hs_saisies_min": 0}),
                "compteurs": {},
            }
            agents_acc[user.id] = acc

        global_type_meta[st.id] = st
        global_type_minutes[st.id] += eff_min
        global_type_creneaux[st.id] += 1
        global_type_agent_dates[st.id].add((user.id, assign.date))

        c_acc = acc["compteurs"].get(st.id)
        if c_acc is None:
            c_acc = {
                "st": st,
                "minutes": 0,
                "dates": set(),
                "creneaux": 0,
            }
            acc["compteurs"][st.id] = c_acc
        c_acc["minutes"] += eff_min
        c_acc["dates"].add(assign.date)
        c_acc["creneaux"] += 1

        if st.est_heure_repos:
            acc["rest_min"] += eff_min
        else:
            acc["worked_min"] += eff_min
            if eff_min > 0:
                acc["worked_dates"].add(assign.date)
            iso_cal = assign.date.isocalendar()
            week_bucket = acc["weeks"][(iso_cal.year, iso_cal.week)]
            week_bucket["eff_min"] += eff_min
            if st.code.upper() == "HS":
                week_bucket["hs_saisies_min"] += eff_min

    seuil_hebdo_min = round(seuil * 60)

    agents_out: list[dict[str, Any]] = []
    equipes_acc: dict[tuple[int | None, str], dict[str, Any]] = {}
    tot_worked_min = 0
    tot_rest_min = 0
    tot_hs_saisies_min = 0
    tot_hs_dep_min = 0
    tot_hs_total_min = 0

    for acc in agents_acc.values():
        user_obj: User = acc["user"]
        worked_min: int = acc["worked_min"]
        rest_min: int = acc["rest_min"]

        agent_hs_saisies_min = 0
        agent_hs_dep_min = 0
        agent_hs_total_min = 0
        for week_bucket in acc["weeks"].values():
            w_eff = week_bucket["eff_min"]
            w_saisies = week_bucket["hs_saisies_min"]
            w_total = max(w_saisies, max(0, w_eff - seuil_hebdo_min))
            w_dep = max(0, w_total - w_saisies)
            agent_hs_saisies_min += w_saisies
            agent_hs_dep_min += w_dep
            agent_hs_total_min += w_total

        compteurs_out = [
            {
                "type_horaire_id": c["st"].id,
                "type_horaire_code": c["st"].code,
                "type_horaire_nom": c["st"].nom,
                "type_horaire_couleur": c["st"].couleur,
                "est_heure_repos": c["st"].est_heure_repos,
                "heures": _minutes_to_hours(c["minutes"]),
                "minutes": c["minutes"],
                "jours": len(c["dates"]),
                "creneaux": c["creneaux"],
            }
            for c in sorted(
                acc["compteurs"].values(),
                key=lambda item: (
                    item["st"].code.lower(),
                    item["st"].code,
                    item["st"].id,
                ),
            )
        ]

        agent_dict = {
            "user_id": user_obj.id,
            "matricule": user_obj.matricule,
            "nom": user_obj.nom,
            "prenom": user_obj.prenom,
            "service_id": acc["service_id"],
            "service_nom": acc["service_nom"],
            "departement_id": acc["departement_id"],
            "departement_nom": acc["departement_nom"],
            "equipe_id": acc["equipe_id"],
            "equipe_nom": acc["equipe_nom"],
            "heures_travaillees": _minutes_to_hours(worked_min),
            "heures_repos": _minutes_to_hours(rest_min),
            "total_heures": _minutes_to_hours(worked_min + rest_min),
            "jours_travailles": len(acc["worked_dates"]),
            "hs": {
                "saisies": _minutes_to_hours(agent_hs_saisies_min),
                "depassement_hebdo": _minutes_to_hours(agent_hs_dep_min),
                "total": _minutes_to_hours(agent_hs_total_min),
            },
            "compteurs": compteurs_out,
        }
        agents_out.append(agent_dict)

        eq_key = (acc["equipe_id"], acc["equipe_nom"] or "Sans équipe")
        eq_acc = equipes_acc.get(eq_key)
        if eq_acc is None:
            eq_acc = {
                "equipe_id": eq_key[0],
                "equipe_nom": eq_key[1],
                "nb_agents": 0,
                "worked_min": 0,
                "rest_min": 0,
                "hs_total_min": 0,
            }
            equipes_acc[eq_key] = eq_acc
        eq_acc["nb_agents"] += 1
        eq_acc["worked_min"] += worked_min
        eq_acc["rest_min"] += rest_min
        eq_acc["hs_total_min"] += agent_hs_total_min

        tot_worked_min += worked_min
        tot_rest_min += rest_min
        tot_hs_saisies_min += agent_hs_saisies_min
        tot_hs_dep_min += agent_hs_dep_min
        tot_hs_total_min += agent_hs_total_min

    agents_out.sort(key=lambda a: (a["nom"].lower(), a["prenom"].lower(), a["user_id"]))

    par_equipe_out = [
        {
            "equipe_id": eq["equipe_id"],
            "equipe_nom": eq["equipe_nom"],
            "nb_agents": eq["nb_agents"],
            "heures_travaillees": _minutes_to_hours(eq["worked_min"]),
            "heures_repos": _minutes_to_hours(eq["rest_min"]),
            "total_heures": _minutes_to_hours(eq["worked_min"] + eq["rest_min"]),
            "hs_total": _minutes_to_hours(eq["hs_total_min"]),
        }
        for eq in sorted(
            equipes_acc.values(),
            key=lambda item: (item["equipe_nom"].lower(), item["equipe_id"] or -1),
        )
    ]

    par_type_horaire_out = [
        {
            "type_horaire_id": st.id,
            "type_horaire_code": st.code,
            "type_horaire_nom": st.nom,
            "type_horaire_couleur": st.couleur,
            "est_heure_repos": st.est_heure_repos,
            "heures": _minutes_to_hours(global_type_minutes[st.id]),
            "minutes": global_type_minutes[st.id],
            "jours": len(global_type_agent_dates[st.id]),
            "creneaux": global_type_creneaux[st.id],
        }
        for st in sorted(
            global_type_meta.values(),
            key=lambda item: (item.code.lower(), item.code, item.id),
        )
    ]

    return {
        "periode": {"start": start_date, "end": end_date},
        "seuil_hebdo_heures": float(seuil),
        "agents": agents_out,
        "par_equipe": par_equipe_out,
        "par_type_horaire": par_type_horaire_out,
        "totaux": {
            "nb_agents": len(agents_out),
            "heures_travaillees": _minutes_to_hours(tot_worked_min),
            "heures_repos": _minutes_to_hours(tot_rest_min),
            "total_heures": _minutes_to_hours(tot_worked_min + tot_rest_min),
            "hs_saisies": _minutes_to_hours(tot_hs_saisies_min),
            "hs_depassement_hebdo": _minutes_to_hours(tot_hs_dep_min),
            "hs_total": _minutes_to_hours(tot_hs_total_min),
        },
    }

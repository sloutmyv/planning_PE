"""Service de regroupement des listes journalières de transport (API & PDF)."""
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.affectation_agent_poste import AffectationAgentPoste
from app.models.arret_navette import ArretNavette
from app.models.departement import Departement
from app.models.service import Service
from app.models.team import Team
from app.models.trajet import (
    DirectionTrajet,
    Trajet,
    TrajetArret,
    TrajetHoraire,
    TrajetParent,
)
from app.models.transport import Transport, TransportStatut, TypeTransport
from app.models.user import User, UserRole
from app.services.trajet_schedule import (
    ComputedHoraire,
    TrajetScheduleInput,
    build_horaire_specs,
    build_stop_specs,
    compute_trajet_schedule,
    time_minute_key,
)
from app.services.transport_scheduler import resolve_service_tz


async def _get_manager_team_ids(db: AsyncSession, manager: User) -> set[int]:
    conds = [Team.manager_id == manager.id]
    if manager.equipe_id is not None:
        conds.append(Team.id == manager.equipe_id)
    rows = (await db.execute(select(Team.id).where(or_(*conds)))).scalars().all()
    return set(rows)


async def build_daily_transport_lists(
    db: AsyncSession,
    current_user: User,
    *,
    start_date: date,
    end_date: date,
    service_id: int | None = None,
    departement_id: int | None = None,
    equipe_id: int | None = None,
    poste_id: int | None = None,
    user_id: int | None = None,
    enforce_strict_rbac: bool = True,
) -> list[dict[str, Any]]:
    """Retourne les listes journalières regroupées par jour -> horaire -> trajet -> arrêt.

    Seuls les jours possédant au moins un transport non annulé sont retournés.
    Enchaînement des correspondances :
    - `vers_centrale` : un trajet fille affiche aussi le compte/provenance des passagers
      en relais depuis ses parents présents sur le même créneau horaire.
    - `vers_domicile` : un trajet parent affiche aussi le compte/destination des passagers
      poursuivant sur ses trajets fille présents sur le même créneau horaire.
    """
    eff_dept_id = func.coalesce(User.departement_id, Team.departement_id)
    filters: list[Any] = [
        Transport.date >= start_date,
        Transport.date <= end_date,
        Transport.statut != TransportStatut.annule,
        User.is_vacant_placeholder.is_(False),
    ]

    if current_user.role == UserRole.agent:
        if enforce_strict_rbac:
            if service_id is not None and service_id != current_user.service_id:
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="service_id",
                )
            if equipe_id is not None and equipe_id != current_user.equipe_id:
                raise AppError(
                    403,
                    "Accès limité à votre équipe de rattachement",
                    "TEAM_ACCESS_DENIED",
                    field="equipe_id",
                )
            if user_id is not None and user_id != current_user.id:
                raise AppError(
                    403,
                    "Accès limité à vos propres transports",
                    "ACCESS_DENIED",
                    field="user_id",
                )
        filters.append(Transport.user_id == current_user.id)

    elif current_user.role == UserRole.cadre:
        if enforce_strict_rbac and service_id is not None and service_id != current_user.service_id:
            raise AppError(
                403,
                "Accès limité à votre service de rattachement",
                "SERVICE_ACCESS_DENIED",
                field="service_id",
            )
        if current_user.service_id is None:
            return []
        if enforce_strict_rbac and departement_id is not None:
            dept = await db.get(Departement, departement_id)
            if dept is not None and dept.service_id != current_user.service_id:
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="departement_id",
                )
        if enforce_strict_rbac and equipe_id is not None:
            team_svc = (
                await db.execute(
                    select(Departement.service_id)
                    .join(Team, Team.departement_id == Departement.id)
                    .where(Team.id == equipe_id)
                )
            ).scalar_one_or_none()
            if team_svc is not None and team_svc != current_user.service_id:
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="equipe_id",
                )
        if enforce_strict_rbac and user_id is not None:
            target_user = await db.get(User, user_id)
            if target_user is not None and target_user.service_id != current_user.service_id:
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="user_id",
                )
        filters.append(Transport.service_id == current_user.service_id)

    elif current_user.role == UserRole.manager:
        allowed_team_ids = await _get_manager_team_ids(db, current_user)
        if enforce_strict_rbac:
            if service_id is not None and service_id != current_user.service_id:
                raise AppError(
                    403,
                    "Accès limité à votre service de rattachement",
                    "SERVICE_ACCESS_DENIED",
                    field="service_id",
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
                    target_user is not None
                    and target_user.equipe_id not in allowed_team_ids
                ):
                    raise AppError(
                        403,
                        "Accès limité à vos équipes",
                        "ACCESS_DENIED",
                        field="user_id",
                    )
        if not allowed_team_ids:
            return []
        filters.append(User.equipe_id.in_(allowed_team_ids))
        if current_user.service_id is not None:
            filters.append(Transport.service_id == current_user.service_id)

    if service_id is not None:
        filters.append(Transport.service_id == service_id)
    if departement_id is not None:
        filters.append(eff_dept_id == departement_id)
    if equipe_id is not None:
        filters.append(User.equipe_id == equipe_id)
    if user_id is not None:
        filters.append(Transport.user_id == user_id)

    stmt = (
        select(Transport, User, Team.nom, ArretNavette.nom)
        .join(User, Transport.user_id == User.id)
        .join(ArretNavette, Transport.arret_navette_id == ArretNavette.id)
        .outerjoin(Team, User.equipe_id == Team.id)
        .where(*filters)
        .order_by(
            Transport.date.asc(),
            Transport.type.asc(),
            User.nom.asc(),
            User.prenom.asc(),
            Transport.id.asc(),
        )
    )
    rows = (await db.execute(stmt)).all()
    if not rows:
        return []

    # Filtre optionnel par poste actif à la date du transport
    if poste_id is not None:
        uid_set = sorted({u.id for _tr, u, _eq, _an in rows})
        aff_rows = (
            await db.execute(
                select(
                    AffectationAgentPoste.user_id,
                    AffectationAgentPoste.poste_id,
                    AffectationAgentPoste.date_debut,
                    AffectationAgentPoste.date_fin,
                ).where(
                    AffectationAgentPoste.user_id.in_(uid_set),
                    AffectationAgentPoste.date_debut <= end_date,
                    or_(
                        AffectationAgentPoste.date_fin.is_(None),
                        AffectationAgentPoste.date_fin >= start_date,
                    ),
                )
                .order_by(
                    AffectationAgentPoste.date_debut.desc(),
                    AffectationAgentPoste.id.desc(),
                )
            )
        ).all()
        postes_by_user: dict[int, list[tuple[int, date, date | None]]] = {}
        for uid, pid, deb, fin in aff_rows:
            postes_by_user.setdefault(uid, []).append((pid, deb, fin))

        filtered_rows = []
        for row_tuple in rows:
            tr, u, _eq, _an = row_tuple
            matched_poste = False
            for pid, deb, fin in postes_by_user.get(u.id, []):
                if deb <= tr.date and (fin is None or fin >= tr.date):
                    matched_poste = pid == poste_id
                    break
            if matched_poste:
                filtered_rows.append(row_tuple)
        rows = filtered_rows
        if not rows:
            return []

    # Chargement des trajets & horaires des services présents
    svc_ids = sorted({tr.service_id for tr, _u, _eq, _an in rows})
    svc_tz_rows = (
        await db.execute(
            select(Service.id, Service.fuseau_horaire)
            .where(Service.id.in_(svc_ids))
            .order_by(Service.id.asc())
        )
    ).all()
    primary_tz_name = svc_tz_rows[0][1] if svc_tz_rows else "Pacific/Noumea"
    tz = resolve_service_tz(primary_tz_name)
    now_local = datetime.now(tz)
    today_local = now_local.date()
    now_time = now_local.time()

    trajets = (
        await db.execute(
            select(Trajet)
            .where(Trajet.service_id.in_(svc_ids))
            .order_by(Trajet.id.asc())
        )
    ).scalars().all()
    trajets_by_id: dict[int, Trajet] = {t.id: t for t in trajets}
    all_trajet_ids = set(trajets_by_id.keys())

    parent_ids_by_enfant: dict[int, list[int]] = {}
    child_ids_by_parent: dict[int, list[int]] = {}
    eff_by_trajet_and_site: dict[tuple[int, tuple[int, int]], ComputedHoraire] = {}

    if all_trajet_ids:
        tp_rows = (
            await db.execute(
                select(TrajetParent.enfant_trajet_id, TrajetParent.parent_trajet_id)
                .where(
                    or_(
                        TrajetParent.enfant_trajet_id.in_(all_trajet_ids),
                        TrajetParent.parent_trajet_id.in_(all_trajet_ids),
                    )
                )
                .order_by(TrajetParent.id.asc())
            )
        ).all()
        for eid, pid in tp_rows:
            if eid in trajets_by_id and pid in trajets_by_id:
                p_list = parent_ids_by_enfant.setdefault(eid, [])
                if pid not in p_list:
                    p_list.append(pid)
                c_list = child_ids_by_parent.setdefault(pid, [])
                if eid not in c_list:
                    c_list.append(eid)
        for t in trajets:
            if t.id not in parent_ids_by_enfant and t.parent_trajet_id is not None:
                if t.parent_trajet_id in trajets_by_id:
                    parent_ids_by_enfant[t.id] = [t.parent_trajet_id]
                    c_list = child_ids_by_parent.setdefault(t.parent_trajet_id, [])
                    if t.id not in c_list:
                        c_list.append(t.id)

        ta_rows = (
            await db.execute(
                select(TrajetArret)
                .where(TrajetArret.trajet_id.in_(all_trajet_ids))
                .order_by(
                    TrajetArret.trajet_id.asc(),
                    TrajetArret.ordre.asc(),
                    TrajetArret.id.asc(),
                )
            )
        ).scalars().all()
        ta_by_trajet: dict[int, list[TrajetArret]] = {}
        arret_ids: set[int] = set()
        for ta in ta_rows:
            ta_by_trajet.setdefault(ta.trajet_id, []).append(ta)
            arret_ids.add(ta.arret_navette_id)
        for t in trajets:
            arret_ids.update(t.arrets_ordonnes or [])

        th_rows = (
            await db.execute(
                select(TrajetHoraire)
                .where(TrajetHoraire.trajet_id.in_(all_trajet_ids))
                .order_by(
                    TrajetHoraire.trajet_id.asc(),
                    TrajetHoraire.heure_sur_site.asc(),
                    TrajetHoraire.id.asc(),
                )
            )
        ).scalars().all()
        th_by_trajet: dict[int, list[TrajetHoraire]] = {}
        for th in th_rows:
            th_by_trajet.setdefault(th.trajet_id, []).append(th)

        arrets_by_id: dict[int, ArretNavette] = {}
        if arret_ids:
            arrets = (
                await db.execute(
                    select(ArretNavette).where(ArretNavette.id.in_(arret_ids))
                )
            ).scalars().all()
            arrets_by_id = {a.id: a for a in arrets}

        specs_by_id: dict[int, TrajetScheduleInput] = {
            t.id: TrajetScheduleInput(
                direction=t.direction,
                temps_vers_service_minutes=int(t.temps_vers_service_minutes or 0),
                stops=build_stop_specs(t, arrets_by_id, ta_by_trajet.get(t.id)),
                horaires=build_horaire_specs(th_by_trajet.get(t.id)),
            )
            for t in trajets
        }
        for t in trajets:
            p_ids = parent_ids_by_enfant.get(t.id, [])
            parent_specs = [specs_by_id[pid] for pid in p_ids if pid in specs_by_id]
            _duree, _own, eff_horaires = compute_trajet_schedule(
                specs_by_id[t.id], parent_specs=parent_specs
            )
            for h in eff_horaires:
                eff_by_trajet_and_site[(t.id, time_minute_key(h.heure_sur_site))] = h

    # Groupage : date -> (slot_time, type) -> list[(Transport, User, equipe_nom, arret_nom)]
    by_day: dict[
        date, dict[tuple[time | None, TypeTransport], list[tuple[Transport, User, str | None, str]]]
    ] = {}
    for row_tuple in rows:
        tr, _u, _eq, _an = row_tuple
        slot_time = tr.heure_sur_site if tr.heure_sur_site is not None else tr.heure_estimee
        by_day.setdefault(tr.date, {}).setdefault((slot_time, tr.type), []).append(row_tuple)

    result_days: list[dict[str, Any]] = []
    for day in sorted(by_day.keys()):
        slots_map = by_day[day]
        sorted_slot_keys = sorted(
            slots_map.keys(),
            key=lambda k: (
                k[0] is None,
                k[0] or time.min,
                0 if k[1] == TypeTransport.aller else 1,
            ),
        )
        creneaux_out: list[dict[str, Any]] = []
        day_total = 0

        for slot_time, t_type in sorted_slot_keys:
            slot_rows = slots_map[(slot_time, t_type)]
            direction = (
                DirectionTrajet.vers_centrale
                if t_type == TypeTransport.aller
                else DirectionTrajet.vers_domicile
            )
            direct_by_trajet: dict[
                int | None, list[tuple[Transport, User, str | None, str]]
            ] = {}
            for row_tuple in slot_rows:
                direct_by_trajet.setdefault(row_tuple[0].trajet_id, []).append(row_tuple)

            included_trajet_ids: set[int | None] = set(direct_by_trajet.keys())
            # Inclure les trajets reliés pour matérialiser la correspondance parent <-> fille
            for tid in list(direct_by_trajet.keys()):
                if tid is None or tid not in trajets_by_id:
                    continue
                if direction == DirectionTrajet.vers_centrale:
                    for cid in child_ids_by_parent.get(tid, []):
                        child_obj = trajets_by_id.get(cid)
                        if (
                            child_obj is not None
                            and child_obj.actif
                            and child_obj.direction == direction
                        ):
                            included_trajet_ids.add(cid)
                else:
                    for pid in parent_ids_by_enfant.get(tid, []):
                        parent_obj = trajets_by_id.get(pid)
                        if (
                            parent_obj is not None
                            and parent_obj.actif
                            and parent_obj.direction == direction
                        ):
                            included_trajet_ids.add(pid)

            def _trajet_sort_key(tid: int | None) -> tuple[int, int, str, int]:
                if tid is None:
                    return (2, 0, "zzzz", 0)
                t_obj = trajets_by_id.get(tid)
                is_child = bool(parent_ids_by_enfant.get(tid))
                return (
                    0 if not is_child else 1,
                    0,
                    (t_obj.nom.lower() if t_obj is not None else ""),
                    tid,
                )

            trajets_out: list[dict[str, Any]] = []
            for tid in sorted(included_trajet_ids, key=_trajet_sort_key):
                direct_rows = direct_by_trajet.get(tid, [])
                t_obj = trajets_by_id.get(tid) if tid is not None else None
                p_ids = parent_ids_by_enfant.get(tid, []) if tid is not None else []
                is_child = bool(p_ids)

                correspondance_count = 0
                correspondance_sources: list[str] = []
                if tid is not None:
                    if direction == DirectionTrajet.vers_centrale and is_child:
                        for pid in p_ids:
                            cnt = len(direct_by_trajet.get(pid, []))
                            if cnt > 0:
                                p_obj = trajets_by_id.get(pid)
                                p_nom = p_obj.nom if p_obj is not None else f"Trajet #{pid}"
                                correspondance_count += cnt
                                correspondance_sources.append(f"{p_nom} ({cnt})")
                    elif direction == DirectionTrajet.vers_domicile and not is_child:
                        for cid in child_ids_by_parent.get(tid, []):
                            cnt = len(direct_by_trajet.get(cid, []))
                            if cnt > 0:
                                c_obj = trajets_by_id.get(cid)
                                c_nom = c_obj.nom if c_obj is not None else f"Trajet #{cid}"
                                correspondance_count += cnt
                                correspondance_sources.append(f"{c_nom} ({cnt})")

                direct_by_arret: dict[int, list[tuple[Transport, User, str | None, str]]] = {}
                for row_tuple in direct_rows:
                    direct_by_arret.setdefault(row_tuple[0].arret_navette_id, []).append(
                        row_tuple
                    )

                def _serialize_passengers(
                    items: list[tuple[Transport, User, str | None, str]],
                ) -> list[dict[str, Any]]:
                    sorted_items = sorted(
                        items,
                        key=lambda x: (
                            x[1].nom.lower(),
                            x[1].prenom.lower(),
                            x[1].matricule.lower(),
                            x[0].id,
                        ),
                    )
                    return [
                        {
                            "transport_id": tr.id,
                            "user_id": u.id,
                            "matricule": u.matricule,
                            "nom": u.nom,
                            "prenom": u.prenom,
                            "equipe_nom": eq_nom,
                            "statut": tr.statut,
                            "heure_estimee": tr.heure_estimee,
                            "is_manual": tr.is_manual,
                            "commentaire": tr.commentaire,
                        }
                        for tr, u, eq_nom, _an in sorted_items
                    ]

                computed_h = (
                    eff_by_trajet_and_site.get((tid, time_minute_key(slot_time)))
                    if tid is not None and slot_time is not None
                    else None
                )
                arrets_out: list[dict[str, Any]] = []
                used_arret_ids: set[int] = set()
                if computed_h is not None:
                    for p in computed_h.passages_arrets:
                        used_arret_ids.add(p.arret_navette_id)
                        passagers = _serialize_passengers(
                            direct_by_arret.get(p.arret_navette_id, [])
                        )
                        if not passagers:
                            continue
                        arrets_out.append(
                            {
                                "arret_navette_id": p.arret_navette_id,
                                "arret_nom": p.arret_nom,
                                "ordre": p.ordre,
                                "heure_passage": p.heure_passage,
                                "passagers": passagers,
                            }
                        )

                extra_arrets = [
                    (aid, items)
                    for aid, items in direct_by_arret.items()
                    if aid not in used_arret_ids
                ]
                extra_arrets.sort(key=lambda pair: (pair[1][0][3].lower(), pair[0]))
                next_ordre = len(arrets_out) + 1
                for aid, items in extra_arrets:
                    passagers = _serialize_passengers(items)
                    if not passagers:
                        continue
                    times_set = {
                        tr.heure_estimee for tr, _u, _eq, _an in items if tr.heure_estimee is not None
                    }
                    arrets_out.append(
                        {
                            "arret_navette_id": aid,
                            "arret_nom": items[0][3],
                            "ordre": next_ordre,
                            "heure_passage": (
                                next(iter(times_set)) if len(times_set) == 1 else None
                            ),
                            "passagers": passagers,
                        }
                    )
                    next_ordre += 1

                if computed_h is not None:
                    heure_depart = computed_h.heure_depart_effective
                elif t_obj is not None and t_obj.heure_depart is not None:
                    heure_depart = t_obj.heure_depart
                else:
                    est_times = [
                        tr.heure_estimee
                        for tr, _u, _eq, _an in direct_rows
                        if tr.heure_estimee is not None
                    ]
                    heure_depart = min(est_times) if est_times else None

                if t_obj is not None:
                    trajet_label = t_obj.nom
                elif direct_rows and all(tr.is_manual for tr, _u, _eq, _an in direct_rows):
                    trajet_label = "Navette manuelle"
                else:
                    trajet_label = "Hors trajet"

                trajets_out.append(
                    {
                        "trajet_id": tid,
                        "trajet_nom": trajet_label,
                        "direction": direction,
                        "heure_depart": heure_depart,
                        "is_child": is_child,
                        "parent_trajet_ids": p_ids,
                        "correspondance_count": correspondance_count,
                        "correspondance_sources": correspondance_sources,
                        "total_passagers": len(direct_rows) + correspondance_count,
                        "arrets": arrets_out,
                    }
                )

            slot_total = len(slot_rows)
            day_total += slot_total
            slot_is_past = (
                day < today_local
                or (
                    day == today_local
                    and slot_time is not None
                    and slot_time < now_time
                )
            )
            creneaux_out.append(
                {
                    "type": t_type,
                    "direction": direction,
                    "heure_sur_site": slot_time,
                    "is_past": slot_is_past,
                    "total_passagers": slot_total,
                    "trajets": trajets_out,
                }
            )

        if day < today_local:
            temporal_status = "past"
        elif day == today_local:
            temporal_status = "today"
        else:
            temporal_status = "future"

        result_days.append(
            {
                "date": day,
                "temporal_status": temporal_status,
                "total_passagers": day_total,
                "creneaux": creneaux_out,
            }
        )

    return result_days

"""Moteur pur de calcul des horaires et passages par arrêt pour les trajets navette."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Sequence

from app.models.arret_navette import ArretNavette
from app.models.trajet import DirectionTrajet, Trajet, TrajetArret, TrajetHoraire


@dataclass(slots=True)
class StopSpec:
    arret_navette_id: int
    arret_nom: str
    ordre: int
    temps_precedent_minutes: int


@dataclass(slots=True)
class HoraireSpec:
    id: int | None
    heure_sur_site: time
    heure_depart_theorique: time | None


@dataclass(slots=True)
class ComputedStopPassage:
    arret_navette_id: int
    arret_nom: str
    ordre: int
    heure_passage: time


@dataclass(slots=True)
class ComputedHoraire:
    id: int | None
    heure_sur_site: time
    heure_depart_theorique: time | None
    heure_depart_calculee: time
    heure_depart_effective: time
    is_manual_override: bool
    inherited_from_parent: bool
    heure_correspondance: time | None
    passages_arrets: list[ComputedStopPassage]


@dataclass(slots=True)
class TrajetScheduleInput:
    direction: DirectionTrajet
    temps_vers_service_minutes: int
    stops: list[StopSpec]
    horaires: list[HoraireSpec]


def shift_time(base: time, delta_minutes: int) -> time:
    """Décale un horaire d'un nombre de minutes (positif ou négatif) modulo 24h."""
    dt = datetime.combine(date(2000, 1, 2), base) + timedelta(minutes=delta_minutes)
    return dt.time()


def time_minute_key(value: time) -> tuple[int, int]:
    """Clé de comparaison à la minute près (HH, MM)."""
    return (value.hour, value.minute)


def build_stop_specs(
    trajet: Trajet,
    arrets_by_id: dict[int, ArretNavette],
    trajet_arrets: Sequence[TrajetArret] | None = None,
) -> list[StopSpec]:
    """Construit la liste ordonnée des arrêts d'un trajet (normalise le 1er arrêt à 0 min).

    Si aucune ligne `TrajetArret` n'existe (données legacy ou fixtures ORM), retombe sur
    `trajet.arrets_ordonnes` avec `temps_precedent_minutes = 0`.
    """
    specs: list[StopSpec] = []
    if trajet_arrets:
        ordered = sorted(trajet_arrets, key=lambda item: (item.ordre, item.id or 0))
        for idx, ta in enumerate(ordered):
            arret = arrets_by_id.get(ta.arret_navette_id)
            nom = arret.nom if arret is not None else f"Arrêt #{ta.arret_navette_id}"
            specs.append(
                StopSpec(
                    arret_navette_id=ta.arret_navette_id,
                    arret_nom=nom,
                    ordre=idx + 1,
                    temps_precedent_minutes=(
                        0 if idx == 0 else max(0, int(ta.temps_precedent_minutes or 0))
                    ),
                )
            )
        return specs

    for idx, aid in enumerate(trajet.arrets_ordonnes or []):
        arret = arrets_by_id.get(aid)
        nom = arret.nom if arret is not None else f"Arrêt #{aid}"
        specs.append(
            StopSpec(
                arret_navette_id=aid,
                arret_nom=nom,
                ordre=idx + 1,
                temps_precedent_minutes=0,
            )
        )
    return specs


def build_horaire_specs(
    trajet_horaires: Sequence[TrajetHoraire] | None,
) -> list[HoraireSpec]:
    """Construit la liste triée des horaires configurés sur un trajet."""
    if not trajet_horaires:
        return []
    ordered = sorted(
        trajet_horaires,
        key=lambda item: (item.heure_sur_site, item.id or 0),
    )
    return [
        HoraireSpec(
            id=item.id,
            heure_sur_site=item.heure_sur_site,
            heure_depart_theorique=item.heure_depart_theorique,
        )
        for item in ordered
    ]


def compute_duree_totale(
    stops: Sequence[StopSpec],
    temps_vers_service_minutes: int,
) -> int:
    """Durée totale du tronçon (somme des temps inter-arrêts + liaison service/relais)."""
    safe_link = max(0, int(temps_vers_service_minutes or 0))
    if not stops:
        return safe_link
    inter_stop = sum(
        max(0, int(stop.temps_precedent_minutes or 0))
        for idx, stop in enumerate(stops)
        if idx > 0
    )
    return inter_stop + safe_link


def _compute_cum_offsets(stops: Sequence[StopSpec]) -> list[int]:
    offsets: list[int] = []
    acc = 0
    for idx, stop in enumerate(stops):
        if idx > 0:
            acc += max(0, int(stop.temps_precedent_minutes or 0))
        offsets.append(acc)
    return offsets


def _time_to_minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def _latest_relay_arrival(
    direction: DirectionTrajet,
    heure_sur_site: time,
    arrivals: Sequence[time],
) -> time | None:
    """Retourne l'arrivée parent la plus tardive au relais pour une heure sur site donnée."""
    if not arrivals:
        return None
    if len(arrivals) == 1:
        return arrivals[0]

    site_min = _time_to_minutes(heure_sur_site)
    best_time = arrivals[0]
    best_score: int | None = None
    for arr in arrivals:
        a_min = _time_to_minutes(arr)
        if direction == DirectionTrajet.vers_centrale:
            delta = (a_min - site_min) % 1440
            if delta > 720:
                delta -= 1440
        else:
            delta = (a_min - site_min) % 1440
        if best_score is None or delta > best_score:
            best_score = delta
            best_time = arr
    return best_time


def _compute_single_horaire(
    *,
    direction: DirectionTrajet,
    stops: Sequence[StopSpec],
    cum_offsets: Sequence[int],
    temps_vers_service_minutes: int,
    duree_totale_minutes: int,
    horaire: HoraireSpec,
    parent_junction: time | None,
    inherited_from_parent: bool,
) -> ComputedHoraire:
    safe_link = max(0, int(temps_vers_service_minutes or 0))

    if parent_junction is not None:
        auto_dep = parent_junction
    elif direction == DirectionTrajet.vers_centrale:
        auto_dep = shift_time(horaire.heure_sur_site, -duree_totale_minutes)
    else:
        auto_dep = horaire.heure_sur_site

    eff_dep = (
        horaire.heure_depart_theorique
        if horaire.heure_depart_theorique is not None
        else auto_dep
    )

    passages: list[ComputedStopPassage] = []
    for idx, stop in enumerate(stops):
        if direction == DirectionTrajet.vers_centrale:
            passage = shift_time(eff_dep, cum_offsets[idx])
        else:
            passage = shift_time(eff_dep, safe_link + cum_offsets[idx])
        passages.append(
            ComputedStopPassage(
                arret_navette_id=stop.arret_navette_id,
                arret_nom=stop.arret_nom,
                ordre=stop.ordre,
                heure_passage=passage,
            )
        )

    return ComputedHoraire(
        id=horaire.id,
        heure_sur_site=horaire.heure_sur_site,
        heure_depart_theorique=horaire.heure_depart_theorique,
        heure_depart_calculee=auto_dep,
        heure_depart_effective=eff_dep,
        is_manual_override=horaire.heure_depart_theorique is not None,
        inherited_from_parent=inherited_from_parent,
        heure_correspondance=parent_junction,
        passages_arrets=passages,
    )


def compute_trajet_schedule(
    spec: TrajetScheduleInput,
    parent_spec: TrajetScheduleInput | None = None,
    parent_specs: Sequence[TrajetScheduleInput] | None = None,
) -> tuple[int, list[ComputedHoraire], list[ComputedHoraire]]:
    """Calcule `(duree_totale_minutes, own_computed_horaires, effective_computed_horaires)`.

    - Enchaînement chronologique unifié `Parent(s) → Relais → Enfant` dans les deux sens :
      l'heure de relais correspond à l'arrivée du parent (`heure_depart_effective + duree_totale`).
      Si plusieurs parents convergent sur une même `heure_sur_site`, la correspondance retient
      l'arrivée parent la plus tardive (modulo 24h autour de `heure_sur_site`).
    - Pour un trajet parent (aucun parent) : `own == effective`.
    - Pour un trajet fille (1 ou plusieurs parents) :
      - `own` correspond aux horaires explicitement enregistrés sur le trajet fille.
      - `effective` vaut `own` s'il est non vide, sinon hérite dynamiquement de l'union triée
        des horaires des parents (`inherited_from_parent=True`).
    """
    normalized_stops = [
        StopSpec(
            arret_navette_id=s.arret_navette_id,
            arret_nom=s.arret_nom,
            ordre=idx + 1,
            temps_precedent_minutes=(
                0 if idx == 0 else max(0, int(s.temps_precedent_minutes or 0))
            ),
        )
        for idx, s in enumerate(spec.stops)
    ]
    safe_link = max(0, int(spec.temps_vers_service_minutes or 0))
    cum_offsets = _compute_cum_offsets(normalized_stops)
    duree_totale = compute_duree_totale(normalized_stops, safe_link)

    if parent_specs is not None:
        resolved_parents = list(parent_specs)
    elif parent_spec is not None:
        resolved_parents = [parent_spec]
    else:
        resolved_parents = []

    parent_arrivals_by_key: dict[tuple[int, int], list[time]] = {}
    inherited_site_by_key: dict[tuple[int, int], time] = {}
    for p_spec in resolved_parents:
        parent_duree, _parent_own, parent_effective = compute_trajet_schedule(
            p_spec, parent_spec=None, parent_specs=[]
        )
        for ph in parent_effective:
            key = time_minute_key(ph.heure_sur_site)
            arrival = shift_time(ph.heure_depart_effective, parent_duree)
            parent_arrivals_by_key.setdefault(key, []).append(arrival)
            inherited_site_by_key.setdefault(key, ph.heure_sur_site)

    has_parents = bool(resolved_parents)

    own_sorted = sorted(spec.horaires, key=lambda item: (item.heure_sur_site, item.id or 0))
    own_computed = [
        _compute_single_horaire(
            direction=spec.direction,
            stops=normalized_stops,
            cum_offsets=cum_offsets,
            temps_vers_service_minutes=safe_link,
            duree_totale_minutes=duree_totale,
            horaire=horaire,
            parent_junction=(
                _latest_relay_arrival(
                    spec.direction,
                    horaire.heure_sur_site,
                    parent_arrivals_by_key.get(time_minute_key(horaire.heure_sur_site), ()),
                )
                if has_parents
                else None
            ),
            inherited_from_parent=False,
        )
        for horaire in own_sorted
    ]

    if has_parents and not own_computed and inherited_site_by_key:
        inherited_computed = [
            _compute_single_horaire(
                direction=spec.direction,
                stops=normalized_stops,
                cum_offsets=cum_offsets,
                temps_vers_service_minutes=safe_link,
                duree_totale_minutes=duree_totale,
                horaire=HoraireSpec(
                    id=None,
                    heure_sur_site=site_time,
                    heure_depart_theorique=None,
                ),
                parent_junction=_latest_relay_arrival(
                    spec.direction,
                    site_time,
                    parent_arrivals_by_key.get(key, ()),
                ),
                inherited_from_parent=True,
            )
            for key, site_time in sorted(inherited_site_by_key.items())
        ]
        return duree_totale, own_computed, inherited_computed

    return duree_totale, own_computed, own_computed

import type {
  DirectionTrajet,
  TrajetArretPassage,
  TrajetHoraire,
} from "./transportApi";

const MINUTES_PER_DAY = 24 * 60;

export interface PreviewStopInput {
  arret_navette_id: number;
  nom: string;
  temps_precedent_minutes: number;
}

export interface PreviewHoraireInput {
  heure_sur_site: string;
  heure_depart_theorique: string | null;
}

export interface PreviewParentInput {
  direction: DirectionTrajet;
  arrets: PreviewStopInput[];
  temps_vers_service_minutes: number;
  horaires: PreviewHoraireInput[];
  horaires_effectifs?: TrajetHoraire[];
}

export interface ComputeTrajetPreviewInput {
  direction: DirectionTrajet;
  arrets: PreviewStopInput[];
  temps_vers_service_minutes: number;
  horaires: PreviewHoraireInput[];
  parent?: PreviewParentInput | null;
  parents?: PreviewParentInput[];
}

export interface ComputeTrajetPreviewResult {
  dureeTotaleMinutes: number;
  horairesEffectifs: TrajetHoraire[];
  isInheritingParent: boolean;
}

export function formatHHMM(value: string | null | undefined): string {
  if (!value) {
    return "";
  }
  const trimmed = value.trim();
  if (!trimmed) {
    return "";
  }
  const parts = trimmed.split(":");
  if (parts.length < 2) {
    return trimmed.length >= 5 ? trimmed.slice(0, 5) : trimmed;
  }
  const h = parts[0].padStart(2, "0").slice(-2);
  const m = parts[1].padStart(2, "0").slice(-2);
  return `${h}:${m}`;
}

export function shiftTimeHHMM(hhmm: string, deltaMinutes: number): string {
  const normalized = formatHHMM(hhmm);
  const parts = normalized.split(":");
  if (parts.length < 2) {
    return normalized;
  }
  const hours = Number(parts[0]);
  const minutes = Number(parts[1]);
  if (Number.isNaN(hours) || Number.isNaN(minutes)) {
    return normalized;
  }
  const total =
    ((hours * 60 + minutes + Math.round(deltaMinutes)) % MINUTES_PER_DAY +
      MINUTES_PER_DAY) %
    MINUTES_PER_DAY;
  const outH = Math.floor(total / 60);
  const outM = total % 60;
  return `${String(outH).padStart(2, "0")}:${String(outM).padStart(2, "0")}`;
}

function normalizeStops(arrets: PreviewStopInput[]): PreviewStopInput[] {
  return arrets.map((stop, idx) => ({
    ...stop,
    temps_precedent_minutes:
      idx === 0 ? 0 : Math.max(0, Math.round(stop.temps_precedent_minutes || 0)),
  }));
}

function computeCumOffsets(arrets: PreviewStopInput[]): number[] {
  const cum: number[] = [];
  let acc = 0;
  for (let i = 0; i < arrets.length; i += 1) {
    if (i > 0) {
      acc += Math.max(0, Math.round(arrets[i].temps_precedent_minutes || 0));
    }
    cum.push(acc);
  }
  return cum;
}

function computeTotalDuration(
  arrets: PreviewStopInput[],
  tempsVersServiceMinutes: number,
): number {
  const safeTail = Math.max(0, Math.round(tempsVersServiceMinutes || 0));
  if (arrets.length === 0) {
    return safeTail;
  }
  const sumBetweenStops = arrets.reduce(
    (sum, s, idx) => sum + (idx === 0 ? 0 : Math.max(0, Math.round(s.temps_precedent_minutes || 0))),
    0,
  );
  return sumBetweenStops + safeTail;
}

function toMinutes(hhmm: string): number | null {
  const normalized = formatHHMM(hhmm);
  const parts = normalized.split(":");
  if (parts.length < 2) {
    return null;
  }
  const h = Number(parts[0]);
  const m = Number(parts[1]);
  if (Number.isNaN(h) || Number.isNaN(m)) {
    return null;
  }
  return h * 60 + m;
}

function pickLatestRelayArrival(
  direction: DirectionTrajet,
  heureSurSite: string,
  arrivals: string[],
): string | null {
  if (arrivals.length === 0) {
    return null;
  }
  if (arrivals.length === 1) {
    return arrivals[0];
  }
  const siteMin = toMinutes(heureSurSite);
  if (siteMin === null) {
    return arrivals[0];
  }
  let bestTime = arrivals[0];
  let bestScore: number | null = null;
  for (const arr of arrivals) {
    const aMin = toMinutes(arr);
    if (aMin === null) {
      continue;
    }
    let delta = ((aMin - siteMin) % MINUTES_PER_DAY + MINUTES_PER_DAY) % MINUTES_PER_DAY;
    if (direction === "vers_centrale" && delta > 720) {
      delta -= MINUTES_PER_DAY;
    }
    if (bestScore === null || delta > bestScore) {
      bestScore = delta;
      bestTime = arr;
    }
  }
  return bestTime;
}

function computeSingleSchedule(params: {
  direction: DirectionTrajet;
  arrets: PreviewStopInput[];
  cumOffsets: number[];
  tempsVersServiceMinutes: number;
  dureeTotaleMinutes: number;
  heureSurSite: string;
  heureDepartTheorique: string | null;
  parentJunction: string | null;
  inheritedFromParent: boolean;
}): TrajetHoraire {
  const {
    direction,
    arrets,
    cumOffsets,
    tempsVersServiceMinutes,
    dureeTotaleMinutes,
    heureSurSite,
    heureDepartTheorique,
    parentJunction,
    inheritedFromParent,
  } = params;

  const hSite = formatHHMM(heureSurSite);
  const override = formatHHMM(heureDepartTheorique) || null;
  const safeTail = Math.max(0, Math.round(tempsVersServiceMinutes || 0));

  const autoDep =
    parentJunction !== null
      ? parentJunction
      : direction === "vers_centrale"
        ? shiftTimeHHMM(hSite, -dureeTotaleMinutes)
        : hSite;

  const effDep = override ?? autoDep;

  const passages: TrajetArretPassage[] = arrets.map((stop, idx) => {
    const heurePassage =
      direction === "vers_centrale"
        ? shiftTimeHHMM(effDep, cumOffsets[idx])
        : shiftTimeHHMM(effDep, safeTail + cumOffsets[idx]);
    return {
      arret_navette_id: stop.arret_navette_id,
      arret_nom: stop.nom,
      ordre: idx + 1,
      heure_passage: heurePassage,
    };
  });

  return {
    id: null,
    heure_sur_site: hSite,
    heure_depart_theorique: override,
    heure_depart_calculee: autoDep,
    heure_depart_effective: effDep,
    is_manual_override: override !== null,
    inherited_from_parent: inheritedFromParent,
    heure_correspondance: parentJunction,
    passages_arrets: passages,
  };
}

function getParentJunctionMap(parent: PreviewParentInput): Map<string, string> {
  const map = new Map<string, string>();
  const parentStops = normalizeStops(parent.arrets);
  const parentTotal = computeTotalDuration(
    parentStops,
    parent.temps_vers_service_minutes,
  );
  const safeParentTail = Math.max(0, Math.round(parent.temps_vers_service_minutes || 0));

  if (parent.horaires_effectifs && parent.horaires_effectifs.length > 0) {
    for (const h of parent.horaires_effectifs) {
      const key = formatHHMM(h.heure_sur_site);
      if (!key) continue;
      const effDep = formatHHMM(h.heure_depart_effective);
      map.set(key, shiftTimeHHMM(effDep, parentTotal));
    }
    return map;
  }

  const parentCum = computeCumOffsets(parentStops);
  for (const h of parent.horaires) {
    const key = formatHHMM(h.heure_sur_site);
    if (!key) continue;
    const computed = computeSingleSchedule({
      direction: parent.direction,
      arrets: parentStops,
      cumOffsets: parentCum,
      tempsVersServiceMinutes: safeParentTail,
      dureeTotaleMinutes: parentTotal,
      heureSurSite: key,
      heureDepartTheorique: h.heure_depart_theorique,
      parentJunction: null,
      inheritedFromParent: false,
    });
    map.set(key, shiftTimeHHMM(computed.heure_depart_effective, parentTotal));
  }

  return map;
}

export function computeTrajetPreview(
  input: ComputeTrajetPreviewInput,
): ComputeTrajetPreviewResult {
  const stops = normalizeStops(input.arrets);
  const cumOffsets = computeCumOffsets(stops);
  const safeTail = Math.max(0, Math.round(input.temps_vers_service_minutes || 0));
  const dureeTotaleMinutes = computeTotalDuration(stops, safeTail);

  const parentsList =
    input.parents !== undefined
      ? input.parents
      : input.parent
        ? [input.parent]
        : [];
  const hasParents = parentsList.length > 0;

  const arrivalsByKey = new Map<string, string[]>();
  const inheritedSiteKeys = new Set<string>();
  for (const p of parentsList) {
    const pMap = getParentJunctionMap(p);
    for (const [key, arrival] of pMap.entries()) {
      const existing = arrivalsByKey.get(key) ?? [];
      existing.push(arrival);
      arrivalsByKey.set(key, existing);
      inheritedSiteKeys.add(key);
    }
  }

  const isInheritingParent = hasParents && input.horaires.length === 0;

  const sourceHoraires: Array<{
    heure_sur_site: string;
    heure_depart_theorique: string | null;
  }> = isInheritingParent
    ? Array.from(inheritedSiteKeys)
        .sort((a, b) => a.localeCompare(b))
        .map((site) => ({
          heure_sur_site: site,
          heure_depart_theorique: null,
        }))
    : input.horaires
        .map((h) => ({
          heure_sur_site: formatHHMM(h.heure_sur_site),
          heure_depart_theorique: formatHHMM(h.heure_depart_theorique) || null,
        }))
        .filter((h) => Boolean(h.heure_sur_site));

  const horairesEffectifs = sourceHoraires.map((h) => {
    const junction = hasParents
      ? pickLatestRelayArrival(
          input.direction,
          h.heure_sur_site,
          arrivalsByKey.get(h.heure_sur_site) ?? [],
        )
      : null;
    return computeSingleSchedule({
      direction: input.direction,
      arrets: stops,
      cumOffsets,
      tempsVersServiceMinutes: safeTail,
      dureeTotaleMinutes,
      heureSurSite: h.heure_sur_site,
      heureDepartTheorique: h.heure_depart_theorique,
      parentJunction: junction,
      inheritedFromParent: isInheritingParent,
    });
  });

  return {
    dureeTotaleMinutes,
    horairesEffectifs,
    isInheritingParent,
  };
}

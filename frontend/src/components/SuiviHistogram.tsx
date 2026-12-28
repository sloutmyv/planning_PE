import { useMemo, useState } from "react";
import type { ShiftTypeCategorie } from "../lib/adminApi";
import type { SuiviHeuresResponse, SuiviTypeHoraireCompteur } from "../lib/suiviApi";

export type HistogramMetric = "heures" | "creneaux";

const AGENT_PALETTE = [
  "#2563eb", // blue-600
  "#ea580c", // orange-600
  "#059669", // emerald-600
  "#7c3aed", // violet-600
  "#dc2626", // red-600
  "#0891b2", // cyan-600
  "#d97706", // amber-600
  "#db2777", // pink-600
  "#4f46e5", // indigo-600
  "#65a30d", // lime-600
  "#0d9488", // teal-600
  "#9333ea", // purple-600
] as const;

const HOUR_FORMATTER = new Intl.NumberFormat("fr-FR", {
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});

function formatHeures(value: number): string {
  const rounded = Math.round(value * 100) / 100;
  const normalized = Object.is(rounded, -0) ? 0 : rounded;
  return `${HOUR_FORMATTER.format(normalized)} h`;
}

function formatMetricValue(value: number, metric: HistogramMetric): string {
  if (metric === "heures") return formatHeures(value);
  return String(Math.round(value));
}

function formatAxisTick(value: number, metric: HistogramMetric): string {
  if (metric === "heures") {
    const rounded = Math.round(value * 100) / 100;
    const normalized = Object.is(rounded, -0) ? 0 : rounded;
    return `${HOUR_FORMATTER.format(normalized)} h`;
  }
  return String(Math.round(value));
}

function computeNiceMax(rawMax: number, tickCount: number, isInteger: boolean): number {
  if (rawMax <= 0) {
    return isInteger ? tickCount : 10;
  }

  const roughStep = rawMax / tickCount;
  const magnitude = Math.pow(10, Math.floor(Math.log10(roughStep)));
  const normalized = roughStep / magnitude;

  const candidates = isInteger ? [1, 2, 5, 10] : [1, 2, 2.5, 5, 10];
  let niceStepFactor = candidates[candidates.length - 1];
  for (const candidate of candidates) {
    if (normalized <= candidate) {
      niceStepFactor = candidate;
      break;
    }
  }

  let niceStep = niceStepFactor * magnitude;
  if (isInteger) {
    niceStep = Math.max(1, Math.ceil(niceStep));
  }

  return niceStep * tickCount;
}

interface BarDatum {
  key: string;
  userId: number | null;
  agentLabel: string;
  typeCode: string;
  typeNom: string;
  categorie: ShiftTypeCategorie;
  heures: number;
  creneaux: number;
  jours: number;
  value: number;
  color: string;
}

interface CategoryGroup {
  typeHoraireId: number;
  code: string;
  nom: string;
  couleur: string;
  bars: BarDatum[];
}

interface TooltipState {
  bar: BarDatum;
  leftPx: number;
  topPx: number;
}

interface SuiviHistogramProps {
  data: SuiviHeuresResponse;
}

const CHART_HEIGHT = 280;
const MARGIN_TOP = 32;
const MARGIN_RIGHT = 24;
const MARGIN_BOTTOM = 54;
const MARGIN_LEFT = 64;
const PLOT_HEIGHT = CHART_HEIGHT - MARGIN_TOP - MARGIN_BOTTOM;
const TICK_COUNT = 4;
const MIN_SVG_WIDTH = 560;
const SINGLE_BAR_WIDTH = 44;
const MULTI_BAR_WIDTH = 26;
const BAR_GAP = 6;
const GROUP_PADDING = 28;
const MIN_GROUP_WIDTH = 84;

export default function SuiviHistogram({ data }: SuiviHistogramProps) {
  const [metric, setMetric] = useState<HistogramMetric>("heures");
  const [highlightedAgentId, setHighlightedAgentId] = useState<number | null>(null);
  const [tooltip, setTooltip] = useState<TooltipState | null>(null);

  const isMultiAgent = data.agents.length > 1;

  const agentColorMap = useMemo(() => {
    const map = new Map<number, string>();
    data.agents.forEach((agent, index) => {
      map.set(agent.user_id, AGENT_PALETTE[index % AGENT_PALETTE.length]);
    });
    return map;
  }, [data.agents]);

  const categories = useMemo<CategoryGroup[]>(() => {
    const agentCounterMaps = data.agents.map((agent) => {
      const byType = new Map<number, SuiviTypeHoraireCompteur>();
      for (const c of agent.compteurs) {
        byType.set(c.type_horaire_id, c);
      }
      return { agent, byType };
    });

    return data.par_type_horaire.map((cat) => {
      const bars: BarDatum[] = [];

      if (isMultiAgent) {
        for (const { agent, byType } of agentCounterMaps) {
          const counter = byType.get(cat.type_horaire_id);
          if (!counter) continue;
          const value = metric === "heures" ? counter.heures : counter.creneaux;
          if (value <= 0) continue;

          const agentLabel = `${agent.nom} ${agent.prenom}`;
          bars.push({
            key: `${cat.type_horaire_id}-${agent.user_id}`,
            userId: agent.user_id,
            agentLabel,
            typeCode: cat.type_horaire_code,
            typeNom: cat.type_horaire_nom,
            categorie: cat.categorie ?? (cat.est_heure_repos ? "repos" : "travail"),
            heures: counter.heures,
            creneaux: counter.creneaux,
            jours: counter.jours,
            value,
            color: agentColorMap.get(agent.user_id) ?? cat.type_horaire_couleur,
          });
        }
      } else {
        const singleAgent = data.agents[0];
        const singleCounter = singleAgent
          ? agentCounterMaps[0]?.byType.get(cat.type_horaire_id)
          : undefined;
        const source = singleCounter ?? cat;
        const value = metric === "heures" ? source.heures : source.creneaux;

        if (value > 0) {
          bars.push({
            key: `${cat.type_horaire_id}-${singleAgent?.user_id ?? "all"}`,
            userId: singleAgent?.user_id ?? null,
            agentLabel: singleAgent ? `${singleAgent.nom} ${singleAgent.prenom}` : "Total",
            typeCode: cat.type_horaire_code,
            typeNom: cat.type_horaire_nom,
            categorie: cat.categorie ?? (cat.est_heure_repos ? "repos" : "travail"),
            heures: source.heures,
            creneaux: source.creneaux,
            jours: source.jours,
            value,
            color: cat.type_horaire_couleur,
          });
        }
      }

      return {
        typeHoraireId: cat.type_horaire_id,
        code: cat.type_horaire_code,
        nom: cat.type_horaire_nom,
        couleur: cat.type_horaire_couleur,
        bars,
      };
    });
  }, [data.agents, data.par_type_horaire, isMultiAgent, metric, agentColorMap]);

  const rawMax = useMemo(() => {
    let max = 0;
    for (const cat of categories) {
      for (const bar of cat.bars) {
        if (bar.value > max) max = bar.value;
      }
    }
    return max;
  }, [categories]);

  const hasData = data.par_type_horaire.length > 0 && rawMax > 0;
  const niceMax = useMemo(
    () => computeNiceMax(rawMax, TICK_COUNT, metric === "creneaux"),
    [rawMax, metric],
  );

  const ticks = useMemo(() => {
    const list: number[] = [];
    for (let i = 0; i <= TICK_COUNT; i += 1) {
      list.push((niceMax / TICK_COUNT) * i);
    }
    return list;
  }, [niceMax]);

  const layout = useMemo(() => {
    const barWidth = isMultiAgent ? MULTI_BAR_WIDTH : SINGLE_BAR_WIDTH;
    const rawGroupWidths = categories.map((cat) => {
      const count = Math.max(1, cat.bars.length);
      return Math.max(
        MIN_GROUP_WIDTH,
        count * barWidth + Math.max(0, count - 1) * BAR_GAP + GROUP_PADDING,
      );
    });

    const rawPlotWidth = rawGroupWidths.reduce((sum, w) => sum + w, 0);
    const minPlotWidth = MIN_SVG_WIDTH - MARGIN_LEFT - MARGIN_RIGHT;
    const extraPerGroup =
      rawPlotWidth < minPlotWidth && categories.length > 0
        ? (minPlotWidth - rawPlotWidth) / categories.length
        : 0;

    let cursorX = MARGIN_LEFT;
    const groups = categories.map((cat, index) => {
      const groupWidth = rawGroupWidths[index] + extraPerGroup;
      const groupCenterX = cursorX + groupWidth / 2;
      const barsCount = cat.bars.length;
      const totalBarsWidth =
        barsCount * barWidth + Math.max(0, barsCount - 1) * BAR_GAP;
      const barsStartX = groupCenterX - totalBarsWidth / 2;

      const positionedBars = cat.bars.map((bar, barIndex) => {
        const x = barsStartX + barIndex * (barWidth + BAR_GAP);
        const height = niceMax > 0 ? Math.max(2, (bar.value / niceMax) * PLOT_HEIGHT) : 0;
        const y = MARGIN_TOP + PLOT_HEIGHT - height;
        return { bar, x, y, width: barWidth, height };
      });

      const group = {
        cat,
        groupX: cursorX,
        groupWidth,
        groupCenterX,
        positionedBars,
      };
      cursorX += groupWidth;
      return group;
    });

    const svgWidth = Math.max(MIN_SVG_WIDTH, cursorX + MARGIN_RIGHT);
    const plotWidth = svgWidth - MARGIN_LEFT - MARGIN_RIGHT;

    return { svgWidth, plotWidth, groups };
  }, [categories, isMultiAgent, niceMax]);

  const showTooltipForBar = (
    bar: BarDatum,
    barX: number,
    barWidth: number,
    barY: number,
  ) => {
    const center = barX + barWidth / 2;
    const clampedLeft = Math.max(12, Math.min(layout.svgWidth - 220, center - 90));
    const clampedTop = Math.max(8, barY - 8);
    setTooltip({
      bar,
      leftPx: clampedLeft,
      topPx: clampedTop,
    });
  };

  return (
    <section
      aria-label="Répartition par type d'horaire"
      className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            Répartition par type d&apos;horaire
          </h2>
          {isMultiAgent && (
            <p className="text-xs text-slate-500">
              Barres groupées par agent — survolez un nom dans la légende pour le mettre en évidence.
            </p>
          )}
        </div>

        <div
          role="group"
          aria-label="Unité de l'histogramme"
          className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5"
        >
          <button
            type="button"
            aria-pressed={metric === "heures"}
            onClick={() => {
              setMetric("heures");
              setTooltip(null);
            }}
            className={`rounded-md px-3 py-1 text-xs font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-blue-500 ${
              metric === "heures"
                ? "bg-white text-slate-900 shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            Heures
          </button>
          <button
            type="button"
            aria-pressed={metric === "creneaux"}
            onClick={() => {
              setMetric("creneaux");
              setTooltip(null);
            }}
            className={`rounded-md px-3 py-1 text-xs font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-blue-500 ${
              metric === "creneaux"
                ? "bg-white text-slate-900 shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            Créneaux
          </button>
        </div>
      </div>

      {isMultiAgent && hasData && (
        <div
          aria-label="Légende des agents"
          className="flex flex-wrap items-center gap-2 pt-1"
        >
          {data.agents.map((agent) => {
            const color = agentColorMap.get(agent.user_id) ?? AGENT_PALETTE[0];
            const isHighlighted = highlightedAgentId === agent.user_id;
            const isDimmed = highlightedAgentId !== null && !isHighlighted;
            return (
              <button
                key={agent.user_id}
                type="button"
                onMouseEnter={() => setHighlightedAgentId(agent.user_id)}
                onMouseLeave={() => setHighlightedAgentId(null)}
                onFocus={() => setHighlightedAgentId(agent.user_id)}
                onBlur={() => setHighlightedAgentId(null)}
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium transition-opacity focus:outline-none focus:ring-2 focus:ring-blue-500 ${
                  isHighlighted
                    ? "border-slate-400 bg-slate-100 text-slate-900"
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                } ${isDimmed ? "opacity-40" : "opacity-100"}`}
              >
                <span
                  className="h-2.5 w-2.5 rounded-full shrink-0"
                  style={{ backgroundColor: color }}
                  aria-hidden="true"
                />
                <span>
                  {agent.nom} {agent.prenom}
                </span>
              </button>
            );
          })}
        </div>
      )}

      {!hasData ? (
        <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50/70 px-4 py-10 text-center text-sm text-slate-500">
          Aucune donnée à afficher pour les filtres sélectionnés.
        </div>
      ) : (
        <div className="overflow-x-auto pb-1">
          <div className="relative" style={{ width: layout.svgWidth }}>
            <svg
              width={layout.svgWidth}
              height={CHART_HEIGHT}
              viewBox={`0 0 ${layout.svgWidth} ${CHART_HEIGHT}`}
              className="block select-none"
              role="img"
              aria-label={`Histogramme des ${metric === "heures" ? "heures" : "créneaux"} par type d'horaire`}
            >
              {/* Grille horizontale et axe Y */}
              {ticks.map((tick) => {
                const y = MARGIN_TOP + PLOT_HEIGHT - (tick / niceMax) * PLOT_HEIGHT;
                return (
                  <g key={tick}>
                    <line
                      x1={MARGIN_LEFT}
                      x2={MARGIN_LEFT + layout.plotWidth}
                      y1={y}
                      y2={y}
                      stroke={tick === 0 ? "#94a3b8" : "#e2e8f0"}
                      strokeWidth={tick === 0 ? 1.2 : 1}
                      strokeDasharray={tick === 0 ? undefined : "3 3"}
                    />
                    <text
                      x={MARGIN_LEFT - 10}
                      y={y + 4}
                      textAnchor="end"
                      className="fill-slate-500 text-[11px]"
                    >
                      {formatAxisTick(tick, metric)}
                    </text>
                  </g>
                );
              })}

              {/* Catégories et barres */}
              {layout.groups.map(({ cat, groupCenterX, positionedBars }) => {
                const codeApproxWidth = cat.code.length * 7.5;
                const dotCenterX = groupCenterX - codeApproxWidth / 2 - 6;

                return (
                  <g key={cat.typeHoraireId}>
                    {positionedBars.map(({ bar, x, y, width, height }) => {
                      const isDimmed =
                        isMultiAgent &&
                        highlightedAgentId !== null &&
                        bar.userId !== highlightedAgentId;
                      const formattedValue = formatMetricValue(bar.value, metric);
                      const ariaLabel = `${bar.agentLabel} — ${bar.typeCode} (${bar.typeNom}) : ${formattedValue} (${formatHeures(bar.heures)}, ${bar.creneaux} créneaux, ${bar.jours} j)`;

                      return (
                        <g
                          key={bar.key}
                          style={{
                            opacity: isDimmed ? 0.2 : 1,
                            transition: "opacity 150ms ease",
                          }}
                        >
                          <rect
                            role="img"
                            tabIndex={0}
                            aria-label={ariaLabel}
                            x={x}
                            y={y}
                            width={width}
                            height={height}
                            rx={3}
                            ry={3}
                            fill={bar.color}
                            className="cursor-pointer outline-none focus:stroke-slate-900 focus:stroke-2"
                            onMouseEnter={() => {
                              if (isMultiAgent && bar.userId !== null) {
                                setHighlightedAgentId(bar.userId);
                              }
                              showTooltipForBar(bar, x, width, y);
                            }}
                            onMouseLeave={() => {
                              if (isMultiAgent) setHighlightedAgentId(null);
                              setTooltip(null);
                            }}
                            onFocus={() => {
                              if (isMultiAgent && bar.userId !== null) {
                                setHighlightedAgentId(bar.userId);
                              }
                              showTooltipForBar(bar, x, width, y);
                            }}
                            onBlur={() => {
                              if (isMultiAgent) setHighlightedAgentId(null);
                              setTooltip(null);
                            }}
                          />
                          <text
                            x={x + width / 2}
                            y={Math.max(14, y - 6)}
                            textAnchor="middle"
                            className="fill-slate-700 text-[10px] font-medium pointer-events-none"
                          >
                            {formattedValue}
                          </text>
                        </g>
                      );
                    })}

                    {/* Label axe X avec pastille couleur + code */}
                    <g>
                      <title>
                        {cat.code} — {cat.nom}
                      </title>
                      <circle
                        cx={dotCenterX}
                        cy={CHART_HEIGHT - MARGIN_BOTTOM + 22}
                        r={4}
                        fill={cat.couleur}
                      />
                      <text
                        x={groupCenterX + 4}
                        y={CHART_HEIGHT - MARGIN_BOTTOM + 26}
                        textAnchor="middle"
                        className="fill-slate-800 text-xs font-bold"
                      >
                        {cat.code}
                      </text>
                    </g>
                  </g>
                );
              })}
            </svg>

            {tooltip && (
              <div
                role="tooltip"
                className="pointer-events-none absolute z-10 w-52 rounded-lg border border-slate-200 bg-white/95 px-3 py-2 text-xs shadow-lg backdrop-blur-sm"
                style={{
                  left: tooltip.leftPx,
                  top: Math.max(4, tooltip.topPx - 92),
                }}
              >
                <div className="flex items-center gap-1.5 font-semibold text-slate-900">
                  <span
                    className="h-2.5 w-2.5 rounded-full shrink-0"
                    style={{ backgroundColor: tooltip.bar.color }}
                    aria-hidden="true"
                  />
                  <span className="truncate">{tooltip.bar.agentLabel}</span>
                </div>
                <div className="mt-1 flex items-center gap-1.5 text-slate-700">
                  <span className="font-medium truncate">
                    {tooltip.bar.typeCode} — {tooltip.bar.typeNom}
                  </span>
                  {tooltip.bar.categorie === "repos" && (
                    <span className="shrink-0 rounded-full bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700 ring-1 ring-inset ring-emerald-600/20">
                      Repos
                    </span>
                  )}
                  {tooltip.bar.categorie === "astreinte" && (
                    <span className="shrink-0 rounded-full bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 ring-1 ring-inset ring-amber-600/20">
                      Astreinte
                    </span>
                  )}
                </div>
                <dl className="mt-1.5 grid grid-cols-3 gap-1 border-t border-slate-100 pt-1.5 text-[11px]">
                  <div>
                    <dt className="text-slate-400">Heures</dt>
                    <dd className="font-semibold text-slate-900">
                      {formatHeures(tooltip.bar.heures)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-400">Créneaux</dt>
                    <dd className="font-semibold text-slate-900">{tooltip.bar.creneaux}</dd>
                  </div>
                  <div>
                    <dt className="text-slate-400">Jours</dt>
                    <dd className="font-semibold text-slate-900">{tooltip.bar.jours}</dd>
                  </div>
                </dl>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}

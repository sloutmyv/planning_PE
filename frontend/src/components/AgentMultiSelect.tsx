import { useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";
import type { PlanningMetaAgent } from "../lib/planningApi";

export interface AgentMultiSelectProps {
  id: string;
  agents: PlanningMetaAgent[];
  selectedIds: number[];
  onChange: (ids: number[]) => void;
}

export default function AgentMultiSelect({
  id,
  agents,
  selectedIds,
  onChange,
}: AgentMultiSelectProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [search, setSearch] = useState("");
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!isOpen) return;

    const handleMouseDown = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setIsOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setIsOpen(false);
      }
    };

    document.addEventListener("mousedown", handleMouseDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleMouseDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen]);

  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds]);

  const visibleAgents = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return agents;
    return agents.filter((a) => {
      const hay = `${a.nom} ${a.prenom} ${a.matricule}`.toLowerCase();
      return hay.includes(q);
    });
  }, [agents, search]);

  const triggerLabel = useMemo(() => {
    if (selectedIds.length === 0) return "Tous les agents";
    if (selectedIds.length === 1) {
      const found = agents.find((a) => a.id === selectedIds[0]);
      return found ? `${found.nom} ${found.prenom}` : "1 agent sélectionné";
    }
    return `${selectedIds.length} agents sélectionnés`;
  }, [agents, selectedIds]);

  const handleToggle = (agentId: number) => {
    if (selectedSet.has(agentId)) {
      onChange(selectedIds.filter((item) => item !== agentId));
    } else {
      onChange([...selectedIds, agentId]);
    }
  };

  const handleSelectAllVisible = () => {
    const next = new Set(selectedIds);
    for (const agent of visibleAgents) {
      next.add(agent.id);
    }
    onChange(Array.from(next));
  };

  const handleClear = () => {
    onChange([]);
  };

  return (
    <div ref={containerRef} className="relative">
      <button
        id={id}
        type="button"
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        onClick={() => setIsOpen((prev) => !prev)}
        className="flex h-9 min-w-[210px] max-w-[280px] items-center justify-between gap-2 rounded-md border border-slate-300 bg-white px-2.5 text-sm text-slate-900 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
      >
        <span className="truncate">{triggerLabel}</span>
        <ChevronDown
          className={`h-4 w-4 shrink-0 text-slate-500 transition-transform ${
            isOpen ? "rotate-180" : ""
          }`}
          aria-hidden="true"
        />
      </button>

      {isOpen && (
        <div className="absolute left-0 top-full z-40 mt-1 w-72 rounded-lg border border-slate-200 bg-white shadow-lg">
          <div className="border-b border-slate-100 p-2 space-y-2">
            <input
              type="search"
              aria-label="Rechercher un agent"
              placeholder="Rechercher un agent…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="h-8 w-full rounded-md border border-slate-300 bg-white px-2.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
            />
            <div className="flex items-center justify-between gap-2">
              <button
                type="button"
                onClick={handleSelectAllVisible}
                disabled={visibleAgents.length === 0}
                className="text-xs font-medium text-blue-700 hover:text-blue-900 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Tout sélectionner
              </button>
              <button
                type="button"
                onClick={handleClear}
                disabled={selectedIds.length === 0}
                className="text-xs font-medium text-slate-600 hover:text-slate-900 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Effacer
              </button>
            </div>
          </div>

          <div
            role="listbox"
            aria-multiselectable="true"
            className="max-h-60 overflow-y-auto divide-y divide-slate-100 p-1"
          >
            {visibleAgents.length === 0 ? (
              <p className="px-2.5 py-3 text-center text-xs text-slate-500">
                Aucun agent trouvé.
              </p>
            ) : (
              visibleAgents.map((agent) => {
                const checked = selectedSet.has(agent.id);
                return (
                  <label
                    key={agent.id}
                    className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-xs text-slate-800 hover:bg-slate-50"
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => handleToggle(agent.id)}
                      className="h-3.5 w-3.5 rounded border-slate-300 text-blue-600 focus:ring-2 focus:ring-blue-500"
                    />
                    <span className="truncate">
                      {agent.nom} {agent.prenom} ({agent.matricule})
                    </span>
                  </label>
                );
              })
            )}
          </div>
        </div>
      )}
    </div>
  );
}

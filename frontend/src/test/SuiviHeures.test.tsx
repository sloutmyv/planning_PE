import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type { AuthUser, TokenResponse } from "../lib/api";
import type { PlanningGrid, PlanningMeta } from "../lib/planningApi";
import type { SuiviHeuresResponse } from "../lib/suiviApi";

function makeUser(overrides: Partial<AuthUser> = {}): AuthUser {
  return {
    id: 1,
    matricule: "E1001",
    nom: "Dupont",
    prenom: "Jean",
    email: "j.dupont@planning-pe.local",
    role: "admin",
    statut: "encadrant",
    type_agent: "enercal",
    acces_planning: "ecriture_tout",
    equipe_id: 1,
    departement_id: 1,
    service_id: 1,
    ...overrides,
  };
}

function makeMeta(): PlanningMeta {
  return {
    services: [{ id: 1, code: "PROD", nom: "Production" }],
    departements: [{ id: 1, code: "CENTRALE", nom: "Centrale", service_id: 1, ordre: 1 }],
    equipes: [
      {
        id: 1,
        nom: "Équipe A",
        departement_id: 1,
        service_id: 1,
        couleur: "#2563eb",
        ordre: 1,
      },
      {
        id: 2,
        nom: "Équipe B",
        departement_id: 1,
        service_id: 1,
        couleur: "#16a34a",
        ordre: 2,
      },
    ],
    postes: [{ id: 1, nom: "Chef de quart" }],
    shift_types: [
      {
        id: 2,
        code: "HS",
        nom: "Heures supplémentaires",
        couleur: "#f59e0b",
        utilisable_dans_roulement: false,
        est_heure_repos: false,
      },
      {
        id: 1,
        code: "JT",
        nom: "Jour Terrain",
        couleur: "#0ea5e9",
        utilisable_dans_roulement: true,
        est_heure_repos: false,
      },
      {
        id: 3,
        code: "CA",
        nom: "Congé annuel",
        couleur: "#10b981",
        utilisable_dans_roulement: false,
        est_heure_repos: true,
      },
    ],
    agents: [
      {
        id: 1,
        matricule: "E1001",
        nom: "Dupont",
        prenom: "Jean",
        service_id: 1,
        departement_id: 1,
        equipe_id: 1,
        can_edit: true,
      },
      {
        id: 2,
        matricule: "E1002",
        nom: "Martin",
        prenom: "Claire",
        service_id: 1,
        departement_id: 1,
        equipe_id: 2,
        can_edit: true,
      },
    ],
    default_service_id: 1,
    default_departement_id: 1,
  };
}

function makeGrid(): PlanningGrid {
  return {
    period: "1m",
    reference_date: "2026-12-01",
    period_start: "2026-12-01",
    period_end: "2026-12-03",
    service: { id: 1, code: "PROD", nom: "Production" },
    departement: { id: 1, code: "CENTRALE", nom: "Centrale", service_id: 1, ordre: 1 },
    rows: [],
    deviations: [],
  };
}

function makeSuiviResponse(): SuiviHeuresResponse {
  return {
    periode: { start: "2026-12-01", end: "2026-12-31" },
    agents: [
      {
        user_id: 1,
        matricule: "E1001",
        nom: "Dupont",
        prenom: "Jean",
        service_id: 1,
        service_nom: "Production",
        departement_id: 1,
        departement_nom: "Centrale",
        equipe_id: 1,
        equipe_nom: "Équipe A",
        heures_travaillees: 160,
        heures_repos: 12,
        total_heures: 172,
        jours_travailles: 13,
        compteurs: [
          {
            type_horaire_id: 3,
            type_horaire_code: "CA",
            type_horaire_nom: "Congé annuel",
            type_horaire_couleur: "#10b981",
            est_heure_repos: true,
            heures: 12,
            minutes: 720,
            jours: 1,
            creneaux: 1,
          },
          {
            type_horaire_id: 2,
            type_horaire_code: "HS",
            type_horaire_nom: "Heures supplémentaires",
            type_horaire_couleur: "#f59e0b",
            est_heure_repos: false,
            heures: 4,
            minutes: 240,
            jours: 1,
            creneaux: 2,
          },
          {
            type_horaire_id: 1,
            type_horaire_code: "JT",
            type_horaire_nom: "Jour Terrain",
            type_horaire_couleur: "#0ea5e9",
            est_heure_repos: false,
            heures: 156,
            minutes: 9360,
            jours: 13,
            creneaux: 13,
          },
        ],
      },
    ],
    par_equipe: [
      {
        equipe_id: 1,
        equipe_nom: "Équipe A",
        nb_agents: 1,
        heures_travaillees: 160,
        heures_repos: 12,
        total_heures: 172,
      },
    ],
    par_type_horaire: [
      {
        type_horaire_id: 3,
        type_horaire_code: "CA",
        type_horaire_nom: "Congé annuel",
        type_horaire_couleur: "#10b981",
        est_heure_repos: true,
        heures: 12,
        minutes: 720,
        jours: 1,
        creneaux: 1,
      },
      {
        type_horaire_id: 2,
        type_horaire_code: "HS",
        type_horaire_nom: "Heures supplémentaires",
        type_horaire_couleur: "#f59e0b",
        est_heure_repos: false,
        heures: 4,
        minutes: 240,
        jours: 1,
        creneaux: 2,
      },
      {
        type_horaire_id: 1,
        type_horaire_code: "JT",
        type_horaire_nom: "Jour Terrain",
        type_horaire_couleur: "#0ea5e9",
        est_heure_repos: false,
        heures: 156,
        minutes: 9360,
        jours: 13,
        creneaux: 13,
      },
    ],
    totaux: {
      nb_agents: 1,
      heures_travaillees: 160,
      heures_repos: 12,
      total_heures: 172,
    },
  };
}

function makeMultiAgentSuiviResponse(): SuiviHeuresResponse {
  return {
    periode: { start: "2026-12-01", end: "2026-12-31" },
    agents: [
      {
        user_id: 1,
        matricule: "E1001",
        nom: "Dupont",
        prenom: "Jean",
        service_id: 1,
        service_nom: "Production",
        departement_id: 1,
        departement_nom: "Centrale",
        equipe_id: 1,
        equipe_nom: "Équipe A",
        heures_travaillees: 160,
        heures_repos: 0,
        total_heures: 160,
        jours_travailles: 13,
        compteurs: [
          {
            type_horaire_id: 2,
            type_horaire_code: "HS",
            type_horaire_nom: "Heures supplémentaires",
            type_horaire_couleur: "#f59e0b",
            est_heure_repos: false,
            heures: 4,
            minutes: 240,
            jours: 1,
            creneaux: 2,
          },
          {
            type_horaire_id: 1,
            type_horaire_code: "JT",
            type_horaire_nom: "Jour Terrain",
            type_horaire_couleur: "#0ea5e9",
            est_heure_repos: false,
            heures: 156,
            minutes: 9360,
            jours: 13,
            creneaux: 13,
          },
        ],
      },
      {
        user_id: 2,
        matricule: "E1002",
        nom: "Martin",
        prenom: "Claire",
        service_id: 1,
        service_nom: "Production",
        departement_id: 1,
        departement_nom: "Centrale",
        equipe_id: 2,
        equipe_nom: "Équipe B",
        heures_travaillees: 120,
        heures_repos: 12,
        total_heures: 132,
        jours_travailles: 10,
        compteurs: [
          {
            type_horaire_id: 3,
            type_horaire_code: "CA",
            type_horaire_nom: "Congé annuel",
            type_horaire_couleur: "#10b981",
            est_heure_repos: true,
            heures: 12,
            minutes: 720,
            jours: 1,
            creneaux: 1,
          },
          {
            type_horaire_id: 1,
            type_horaire_code: "JT",
            type_horaire_nom: "Jour Terrain",
            type_horaire_couleur: "#0ea5e9",
            est_heure_repos: false,
            heures: 120,
            minutes: 7200,
            jours: 10,
            creneaux: 10,
          },
        ],
      },
    ],
    par_equipe: [
      {
        equipe_id: 1,
        equipe_nom: "Équipe A",
        nb_agents: 1,
        heures_travaillees: 160,
        heures_repos: 0,
        total_heures: 160,
      },
      {
        equipe_id: 2,
        equipe_nom: "Équipe B",
        nb_agents: 1,
        heures_travaillees: 120,
        heures_repos: 12,
        total_heures: 132,
      },
    ],
    par_type_horaire: [
      {
        type_horaire_id: 3,
        type_horaire_code: "CA",
        type_horaire_nom: "Congé annuel",
        type_horaire_couleur: "#10b981",
        est_heure_repos: true,
        heures: 12,
        minutes: 720,
        jours: 1,
        creneaux: 1,
      },
      {
        type_horaire_id: 2,
        type_horaire_code: "HS",
        type_horaire_nom: "Heures supplémentaires",
        type_horaire_couleur: "#f59e0b",
        est_heure_repos: false,
        heures: 4,
        minutes: 240,
        jours: 1,
        creneaux: 2,
      },
      {
        type_horaire_id: 1,
        type_horaire_code: "JT",
        type_horaire_nom: "Jour Terrain",
        type_horaire_couleur: "#0ea5e9",
        est_heure_repos: false,
        heures: 276,
        minutes: 16560,
        jours: 23,
        creneaux: 23,
      },
    ],
    totaux: {
      nb_agents: 2,
      heures_travaillees: 280,
      heures_repos: 12,
      total_heures: 292,
    },
  };
}

function mockJsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function setupFetchMock(
  user = makeUser(),
  suiviResponse: SuiviHeuresResponse = makeSuiviResponse(),
) {
  const suiviUrls: string[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = typeof input === "string" ? input : input.toString();
    if (url.includes("/auth/refresh")) {
      const token: TokenResponse = {
        access_token: "test-token",
        token_type: "bearer",
        expires_in: 3600,
        user,
      };
      return mockJsonResponse(token);
    }
    if (url.includes("/planning/meta")) {
      return mockJsonResponse(makeMeta());
    }
    if (url.includes("/planning/departement")) {
      return mockJsonResponse(makeGrid());
    }
    if (url.includes("/suivi/heures")) {
      suiviUrls.push(url);
      return mockJsonResponse(suiviResponse);
    }
    return mockJsonResponse({ detail: `Unhandled ${url}` }, 404);
  });

  vi.stubGlobal("fetch", fetchMock);
  return { fetchMock, suiviUrls };
}

function renderRoute(initialEntry = "/suivi") {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("SuiviHeuresPage — contrôle d'accès", () => {
  it("refuse l'accès à /suivi pour un agent (403)", async () => {
    setupFetchMock(makeUser({ role: "agent", acces_planning: "lecture_seul" }));
    renderRoute("/suivi");

    expect(await screen.findByText("Accès non autorisé")).toBeInTheDocument();
    expect(screen.getByText("Erreur 403")).toBeInTheDocument();
  });

  it("masque le lien Suivi heures sur /planning pour un agent", async () => {
    setupFetchMock(makeUser({ role: "agent", acces_planning: "lecture_seul" }));
    renderRoute("/planning");

    expect(await screen.findByText("Jean Dupont")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Suivi heures/i })).not.toBeInTheDocument();
  });

  it.each(["manager", "cadre", "admin"] as const)(
    "affiche le lien Suivi heures sur /planning et autorise /suivi pour %s",
    async (role) => {
      setupFetchMock(makeUser({ role }));
      const { unmount } = renderRoute("/planning");

      expect(await screen.findByRole("link", { name: /Suivi heures/i })).toHaveAttribute(
        "href",
        "/suivi",
      );
      unmount();

      renderRoute("/suivi");
      expect(await screen.findByRole("heading", { name: "Suivi des heures" })).toBeInTheDocument();
    },
  );
});

describe("SuiviHeuresPage — histogramme et onglets", () => {
  it("n'affiche plus le bandeau KPI ni le champ Seuil HS (h)", async () => {
    setupFetchMock();
    renderRoute("/suivi");

    expect(await screen.findByRole("heading", { name: "Suivi des heures" })).toBeInTheDocument();
    await screen.findByText("Dupont Jean");

    expect(screen.queryByRole("region", { name: "Indicateurs clés" })).not.toBeInTheDocument();
    expect(screen.queryByText("Heures sup. (HS)")).not.toBeInTheDocument();
    expect(screen.queryByText("Repos & absences")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Seuil HS (h)")).not.toBeInTheDocument();
  });

  it("affiche l'histogramme en Heures par défaut (avec HS) et bascule vers Créneaux", async () => {
    setupFetchMock();
    renderRoute("/suivi");

    const histogram = await screen.findByRole("region", {
      name: "Répartition par type d'horaire",
    });
    expect(histogram).toBeInTheDocument();

    const heuresBtn = within(histogram).getByRole("button", { name: "Heures" });
    const creneauxBtn = within(histogram).getByRole("button", { name: "Créneaux" });
    expect(heuresBtn).toHaveAttribute("aria-pressed", "true");
    expect(creneauxBtn).toHaveAttribute("aria-pressed", "false");

    // Catégories présentes dont HS
    expect(within(histogram).getByText("CA")).toBeInTheDocument();
    expect(within(histogram).getByText("HS")).toBeInTheDocument();
    expect(within(histogram).getByText("JT")).toBeInTheDocument();

    // Barres mode Heures
    expect(
      within(histogram).getByRole("img", { name: /Dupont Jean — JT.*156 h/i }),
    ).toBeInTheDocument();
    expect(
      within(histogram).getByRole("img", { name: /Dupont Jean — HS.*4 h/i }),
    ).toBeInTheDocument();
    expect(
      within(histogram).getByRole("img", { name: /Dupont Jean — CA.*12 h/i }),
    ).toBeInTheDocument();

    // Bascule vers Créneaux
    fireEvent.click(creneauxBtn);
    expect(heuresBtn).toHaveAttribute("aria-pressed", "false");
    expect(creneauxBtn).toHaveAttribute("aria-pressed", "true");

    expect(
      within(histogram).getByRole("img", { name: /Dupont Jean — JT.*: 13 \(/i }),
    ).toBeInTheDocument();
    expect(
      within(histogram).getByRole("img", { name: /Dupont Jean — HS.*: 2 \(/i }),
    ).toBeInTheDocument();
    expect(
      within(histogram).getByRole("img", { name: /Dupont Jean — CA.*: 1 \(/i }),
    ).toBeInTheDocument();
  });

  it("affiche des barres groupées et une légende des agents en mode multi-agents", async () => {
    setupFetchMock(makeUser(), makeMultiAgentSuiviResponse());
    renderRoute("/suivi");

    const histogram = await screen.findByRole("region", {
      name: "Répartition par type d'horaire",
    });

    const legend = within(histogram).getByLabelText("Légende des agents");
    expect(within(legend).getByRole("button", { name: "Dupont Jean" })).toBeInTheDocument();
    expect(within(legend).getByRole("button", { name: "Martin Claire" })).toBeInTheDocument();

    // Deux barres dans la catégorie JT (Dupont + Martin)
    expect(
      within(histogram).getByRole("img", { name: /Dupont Jean — JT.*156 h/i }),
    ).toBeInTheDocument();
    expect(
      within(histogram).getByRole("img", { name: /Martin Claire — JT.*120 h/i }),
    ).toBeInTheDocument();

    // Une barre pour HS (Dupont) et une pour CA (Martin)
    expect(
      within(histogram).getByRole("img", { name: /Dupont Jean — HS.*4 h/i }),
    ).toBeInTheDocument();
    expect(
      within(histogram).getByRole("img", { name: /Martin Claire — CA.*12 h/i }),
    ).toBeInTheDocument();
  });

  it("permet de basculer entre les 3 onglets allégés sans colonnes HS dédiées", async () => {
    setupFetchMock();
    renderRoute("/suivi");

    await screen.findByText("Dupont Jean");

    // Tab 1: Par agent
    const agentPanel = screen.getByRole("tabpanel", { name: "Par agent" });
    expect(
      within(agentPanel).queryByRole("columnheader", { name: /HS/i }),
    ).not.toBeInTheDocument();

    // Déplier pour voir les compteurs dont HS
    const expandButton = screen.getByRole("button", {
      name: /Afficher le détail de Jean Dupont/i,
    });
    fireEvent.click(expandButton);
    expect(within(agentPanel).getByText("HS — Heures supplémentaires")).toBeInTheDocument();
    expect(within(agentPanel).getByText("JT — Jour Terrain")).toBeInTheDocument();
    const caPillLabel = within(agentPanel).getByText("CA — Congé annuel");
    expect(within(caPillLabel.parentElement!).getByText("Repos")).toBeInTheDocument();

    // Tab 2: Par équipe
    fireEvent.click(screen.getByRole("tab", { name: "Par équipe" }));
    const teamPanel = screen.getByRole("tabpanel", { name: "Par équipe" });
    expect(within(teamPanel).getByRole("cell", { name: "Équipe A" })).toBeInTheDocument();
    expect(
      within(teamPanel).queryByRole("columnheader", { name: /^HS$/i }),
    ).not.toBeInTheDocument();

    // Tab 3: Par type horaire
    fireEvent.click(screen.getByRole("tab", { name: "Par type horaire" }));
    const typePanel = screen.getByRole("tabpanel", { name: "Par type horaire" });
    expect(within(typePanel).getByText("HS — Heures supplémentaires")).toBeInTheDocument();
    expect(within(typePanel).getByText("JT — Jour Terrain")).toBeInTheDocument();
    expect(within(typePanel).getByText("CA — Congé annuel")).toBeInTheDocument();
  });

  it("relance la requête API avec les query params attendus sans seuil_hebdo_heures", async () => {
    const { suiviUrls } = setupFetchMock();
    renderRoute("/suivi");

    await screen.findByText("Dupont Jean");
    await waitFor(() => {
      expect(suiviUrls.length).toBeGreaterThanOrEqual(1);
    });

    const equipeSelect = screen.getByLabelText("Équipe");
    fireEvent.change(equipeSelect, { target: { value: "2" } });

    await waitFor(() => {
      expect(suiviUrls.some((u) => u.includes("equipe_id=2"))).toBe(true);
    });

    const typeSelect = screen.getByLabelText("Type horaire");
    fireEvent.change(typeSelect, { target: { value: "1" } });

    await waitFor(() => {
      expect(suiviUrls.some((u) => u.includes("type_horaire_id=1"))).toBe(true);
    });

    expect(suiviUrls.every((u) => !u.includes("seuil_hebdo_heures"))).toBe(true);
  });

  it("déclenche le téléchargement PDF du suivi sans seuil_hebdo_heures", async () => {
    const originalCreateObjectURL = URL.createObjectURL;
    const originalRevokeObjectURL = URL.revokeObjectURL;
    const createObjectURLMock = vi.fn(() => "blob:mock-suivi-pdf");
    const revokeObjectURLMock = vi.fn();
    Object.defineProperty(URL, "createObjectURL", {
      value: createObjectURLMock,
      configurable: true,
      writable: true,
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      value: revokeObjectURLMock,
      configurable: true,
      writable: true,
    });
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/auth/refresh")) {
        const token: TokenResponse = {
          access_token: "test-token",
          token_type: "bearer",
          expires_in: 3600,
          user: makeUser(),
        };
        return mockJsonResponse(token);
      }
      if (url.includes("/planning/meta")) {
        return mockJsonResponse(makeMeta());
      }
      if (url.includes("/suivi/heures")) {
        return mockJsonResponse(makeSuiviResponse());
      }
      if (url.includes("/api/v1/export/pdf")) {
        return new Response(new Blob(["%PDF-1.4"], { type: "application/pdf" }), {
          status: 200,
          headers: {
            "Content-Type": "application/pdf",
            "Content-Disposition": 'attachment; filename="suivi_test.pdf"',
          },
        });
      }
      return mockJsonResponse({ detail: `Unhandled ${url}` }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    try {
      renderRoute("/suivi");
      await screen.findByText("Dupont Jean");

      const exportButton = screen.getByRole("button", { name: /Exporter PDF/i });
      fireEvent.click(exportButton);

      await waitFor(() => {
        const calledUrls = fetchMock.mock.calls.map(([input]) =>
          typeof input === "string" ? input : input.toString(),
        );
        const exportUrl = calledUrls.find(
          (url) => url.includes("/api/v1/export/pdf") && url.includes("type=suivi"),
        );
        expect(exportUrl).toBeDefined();
        expect(exportUrl).not.toContain("seuil_hebdo_heures");
        expect(createObjectURLMock).toHaveBeenCalledTimes(1);
        expect(clickSpy).toHaveBeenCalledTimes(1);
      });
    } finally {
      Object.defineProperty(URL, "createObjectURL", {
        value: originalCreateObjectURL,
        configurable: true,
        writable: true,
      });
      Object.defineProperty(URL, "revokeObjectURL", {
        value: originalRevokeObjectURL,
        configurable: true,
        writable: true,
      });
      clickSpy.mockRestore();
    }
  });
});

function getLastSuiviDateRange(suiviUrls: string[]): { start: string | null; end: string | null } {
  const lastUrl = suiviUrls[suiviUrls.length - 1];
  const parsed = new URL(lastUrl, "http://localhost");
  return {
    start: parsed.searchParams.get("start_date"),
    end: parsed.searchParams.get("end_date"),
  };
}

describe("SuiviHeuresPage — sélecteur de période", () => {
  it("permet de sélectionner les 5 granularités et envoie les dates exactes à l'API", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 2, 18, 12, 0, 0));

    try {
      const { suiviUrls } = setupFetchMock();
      renderRoute("/suivi");

      await screen.findByText("Dupont Jean");
      const group = screen.getByRole("group", { name: "Granularité de période" });
      const jourBtn = within(group).getByRole("button", { name: "Jour" });
      const semaineBtn = within(group).getByRole("button", { name: "Semaine" });
      const moisBtn = within(group).getByRole("button", { name: "Mois" });
      const trimestreBtn = within(group).getByRole("button", { name: "Trimestre" });
      const anneeBtn = within(group).getByRole("button", { name: "Année" });

      // État initial : Mois courant (mars 2026)
      expect(moisBtn).toHaveAttribute("aria-pressed", "true");
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2026-03-01",
          end: "2026-03-31",
        });
      });

      const cases = [
        { btn: jourBtn, start: "2026-03-18", end: "2026-03-18" },
        { btn: semaineBtn, start: "2026-03-16", end: "2026-03-22" },
        { btn: trimestreBtn, start: "2026-01-01", end: "2026-03-31" },
        { btn: anneeBtn, start: "2026-01-01", end: "2026-12-31" },
        { btn: moisBtn, start: "2026-03-01", end: "2026-03-31" },
      ];

      for (const { btn, start, end } of cases) {
        fireEvent.click(btn);
        expect(btn).toHaveAttribute("aria-pressed", "true");
        for (const other of [jourBtn, semaineBtn, moisBtn, trimestreBtn, anneeBtn]) {
          if (other !== btn) {
            expect(other).toHaveAttribute("aria-pressed", "false");
          }
        }
        await waitFor(() => {
          expect(getLastSuiviDateRange(suiviUrls)).toEqual({ start, end });
        });
      }
    } finally {
      vi.useRealTimers();
    }
  });

  it("navigue avec Période précédente/suivante sans dérive sur les fins de mois et changements d'année", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 0, 31, 12, 0, 0));

    try {
      const { suiviUrls } = setupFetchMock();
      renderRoute("/suivi");

      await screen.findByText("Dupont Jean");
      const prevBtn = screen.getByRole("button", { name: "Période précédente" });
      const nextBtn = screen.getByRole("button", { name: "Période suivante" });
      const group = screen.getByRole("group", { name: "Granularité de période" });

      // Mois : janv 2026 -> févr 2026 (28 jours) -> janv 2026 -> déc 2025
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2026-01-01",
          end: "2026-01-31",
        });
      });

      fireEvent.click(nextBtn);
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2026-02-01",
          end: "2026-02-28",
        });
      });

      fireEvent.click(prevBtn);
      fireEvent.click(prevBtn);
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2025-12-01",
          end: "2025-12-31",
        });
      });

      // Revenir à janv 2026 pour tester les autres granularités ancrées sur today (31 janv 2026)
      fireEvent.click(nextBtn);
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2026-01-01",
          end: "2026-01-31",
        });
      });

      // Jour : 2026-01-31 -> 2026-02-01 -> 2026-01-31
      fireEvent.click(within(group).getByRole("button", { name: "Jour" }));
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2026-01-31",
          end: "2026-01-31",
        });
      });
      fireEvent.click(nextBtn);
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2026-02-01",
          end: "2026-02-01",
        });
      });
      fireEvent.click(prevBtn);
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2026-01-31",
          end: "2026-01-31",
        });
      });

      // Semaine : 2026-01-26..2026-02-01 -> 2026-02-02..2026-02-08
      fireEvent.click(within(group).getByRole("button", { name: "Semaine" }));
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2026-01-26",
          end: "2026-02-01",
        });
      });
      fireEvent.click(nextBtn);
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2026-02-02",
          end: "2026-02-08",
        });
      });

      // Trimestre (ancré sur 2026-02-02 -> T1 2026) -> T4 2025 -> T1 2026
      fireEvent.click(within(group).getByRole("button", { name: "Trimestre" }));
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2026-01-01",
          end: "2026-03-31",
        });
      });
      fireEvent.click(prevBtn);
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2025-10-01",
          end: "2025-12-31",
        });
      });
      fireEvent.click(nextBtn);
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2026-01-01",
          end: "2026-03-31",
        });
      });

      // Année : 2026 -> 2027 -> 2026
      fireEvent.click(within(group).getByRole("button", { name: "Année" }));
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2026-01-01",
          end: "2026-12-31",
        });
      });
      fireEvent.click(nextBtn);
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2027-01-01",
          end: "2027-12-31",
        });
      });
      fireEvent.click(prevBtn);
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2026-01-01",
          end: "2026-12-31",
        });
      });
    } finally {
      vi.useRealTimers();
    }
  });

  it("bascule en mode Personnalisée sur saisie manuelle, décale la fenêtre exacte et désactive les flèches si invalide", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 2, 18, 12, 0, 0));

    try {
      const { suiviUrls } = setupFetchMock();
      renderRoute("/suivi");

      await screen.findByText("Dupont Jean");
      const startInput = screen.getByLabelText("Du");
      const endInput = screen.getByLabelText("Au");
      const prevBtn = screen.getByRole("button", { name: "Période précédente" });
      const nextBtn = screen.getByRole("button", { name: "Période suivante" });
      const group = screen.getByRole("group", { name: "Granularité de période" });

      expect(screen.queryByText("Personnalisée")).not.toBeInTheDocument();

      fireEvent.change(startInput, { target: { value: "2026-03-10" } });
      fireEvent.change(endInput, { target: { value: "2026-03-14" } });

      expect(screen.getByText("Personnalisée")).toBeInTheDocument();
      for (const btn of within(group).getAllByRole("button")) {
        expect(btn).toHaveAttribute("aria-pressed", "false");
      }
      expect(prevBtn).toBeEnabled();
      expect(nextBtn).toBeEnabled();

      // Fenêtre de 5 jours inclusifs : 10..14 -> 15..19 -> 10..14
      fireEvent.click(nextBtn);
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2026-03-15",
          end: "2026-03-19",
        });
      });

      fireEvent.click(prevBtn);
      await waitFor(() => {
        expect(getLastSuiviDateRange(suiviUrls)).toEqual({
          start: "2026-03-10",
          end: "2026-03-14",
        });
      });

      // Plage inversée : flèches désactivées
      fireEvent.change(startInput, { target: { value: "2026-03-20" } });
      fireEvent.change(endInput, { target: { value: "2026-03-10" } });
      expect(prevBtn).toBeDisabled();
      expect(nextBtn).toBeDisabled();
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("SuiviHeuresPage — filtre multi-agents", () => {
  it("permet de sélectionner plusieurs agents, rechercher, retirer des puces, effacer et exporter en PDF", async () => {
    const originalCreateObjectURL = URL.createObjectURL;
    const originalRevokeObjectURL = URL.revokeObjectURL;
    Object.defineProperty(URL, "createObjectURL", {
      value: vi.fn(() => "blob:mock-multi-pdf"),
      configurable: true,
      writable: true,
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      value: vi.fn(),
      configurable: true,
      writable: true,
    });
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    const { fetchMock, suiviUrls } = setupFetchMock(makeUser(), makeMultiAgentSuiviResponse());
    const baseImpl = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/v1/export/pdf")) {
        return new Response(new Blob(["%PDF-1.4"], { type: "application/pdf" }), {
          status: 200,
          headers: {
            "Content-Type": "application/pdf",
            "Content-Disposition": 'attachment; filename="suivi_multi.pdf"',
          },
        });
      }
      return baseImpl(input);
    });

    try {
      renderRoute("/suivi");
      await screen.findByRole("tabpanel", { name: "Par agent" });

      const trigger = screen.getByRole("button", { name: "Agent" });
      expect(trigger).toHaveTextContent("Tous les agents");
      fireEvent.click(trigger);

      const listbox = screen.getByRole("listbox");
      fireEvent.click(within(listbox).getByLabelText("Dupont Jean (E1001)"));
      fireEvent.click(within(listbox).getByLabelText("Martin Claire (E1002)"));

      expect(trigger).toHaveTextContent("2 agents sélectionnés");
      await waitFor(() => {
        const lastUrl = new URL(suiviUrls[suiviUrls.length - 1], "http://localhost");
        expect(lastUrl.searchParams.getAll("user_ids")).toEqual(["1", "2"]);
      });

      const chips = screen.getByLabelText("Agents sélectionnés");
      expect(within(chips).getByText("Dupont Jean")).toBeInTheDocument();
      expect(within(chips).getByText("Martin Claire")).toBeInTheDocument();

      // Recherche dans le dropdown
      const searchInput = screen.getByRole("searchbox", { name: "Rechercher un agent" });
      fireEvent.change(searchInput, { target: { value: "E1002" } });
      expect(within(listbox).queryByLabelText("Dupont Jean (E1001)")).not.toBeInTheDocument();
      expect(within(listbox).getByLabelText("Martin Claire (E1002)")).toBeInTheDocument();
      fireEvent.change(searchInput, { target: { value: "" } });

      // Export PDF transmet user_ids=1&user_ids=2
      fireEvent.click(screen.getByRole("button", { name: /Exporter PDF/i }));
      await waitFor(() => {
        const calledUrls = fetchMock.mock.calls.map(([input]) =>
          typeof input === "string" ? input : input.toString(),
        );
        const exportUrl = calledUrls.find((u) => u.includes("/api/v1/export/pdf"));
        expect(exportUrl).toBeDefined();
        const parsed = new URL(exportUrl!, "http://localhost");
        expect(parsed.searchParams.getAll("user_ids")).toEqual(["1", "2"]);
      });

      // Retirer une puce -> envoie uniquement user_ids=2
      fireEvent.click(within(chips).getByRole("button", { name: "Retirer Dupont Jean" }));
      expect(trigger).toHaveTextContent("Martin Claire");
      await waitFor(() => {
        const lastUrl = new URL(suiviUrls[suiviUrls.length - 1], "http://localhost");
        expect(lastUrl.searchParams.getAll("user_ids")).toEqual(["2"]);
      });

      // Effacer via le dropdown -> aucun user_ids
      fireEvent.click(screen.getByRole("button", { name: "Effacer" }));
      expect(trigger).toHaveTextContent("Tous les agents");
      await waitFor(() => {
        const lastUrl = new URL(suiviUrls[suiviUrls.length - 1], "http://localhost");
        expect(lastUrl.searchParams.getAll("user_ids")).toEqual([]);
      });

      // Sélectionner puis changer d'équipe -> réinitialise la sélection d'agents
      fireEvent.click(within(listbox).getByLabelText("Dupont Jean (E1001)"));
      await waitFor(() => {
        expect(trigger).toHaveTextContent("Dupont Jean");
      });
      fireEvent.change(screen.getByLabelText("Équipe"), { target: { value: "2" } });
      await waitFor(() => {
        expect(trigger).toHaveTextContent("Tous les agents");
        const lastUrl = new URL(suiviUrls[suiviUrls.length - 1], "http://localhost");
        expect(lastUrl.searchParams.getAll("user_ids")).toEqual([]);
        expect(lastUrl.searchParams.get("equipe_id")).toBe("2");
      });
    } finally {
      Object.defineProperty(URL, "createObjectURL", {
        value: originalCreateObjectURL,
        configurable: true,
        writable: true,
      });
      Object.defineProperty(URL, "revokeObjectURL", {
        value: originalRevokeObjectURL,
        configurable: true,
        writable: true,
      });
      clickSpy.mockRestore();
    }
  });
});

describe("SuiviHeuresPage — catégorie astreinte", () => {
  it("affiche la colonne Astreintes, les badges Astreinte et filtre par catégorie astreinte (API + PDF)", async () => {
    const astreinteResponse: SuiviHeuresResponse = {
      periode: { start: "2026-12-01", end: "2026-12-31" },
      agents: [
        {
          user_id: 1,
          matricule: "E1001",
          nom: "Dupont",
          prenom: "Jean",
          service_id: 1,
          service_nom: "Production",
          departement_id: 1,
          departement_nom: "Centrale",
          equipe_id: 1,
          equipe_nom: "Équipe A",
          heures_travaillees: 11,
          heures_repos: 12,
          heures_astreinte: 22,
          total_heures: 45,
          jours_travailles: 1,
          compteurs: [
            {
              type_horaire_id: 10,
              type_horaire_code: "AD",
              type_horaire_nom: "Astreinte à domicile",
              type_horaire_couleur: "#fbbf24",
              categorie: "astreinte",
              est_heure_repos: false,
              heures: 10,
              minutes: 600,
              jours: 1,
              creneaux: 1,
            },
            {
              type_horaire_id: 11,
              type_horaire_code: "AS",
              type_horaire_nom: "Astreinte sur site",
              type_horaire_couleur: "#f59e0b",
              categorie: "astreinte",
              est_heure_repos: false,
              heures: 12,
              minutes: 720,
              jours: 1,
              creneaux: 1,
            },
          ],
        },
      ],
      par_equipe: [
        {
          equipe_id: 1,
          equipe_nom: "Équipe A",
          nb_agents: 1,
          heures_travaillees: 11,
          heures_repos: 12,
          heures_astreinte: 22,
          total_heures: 45,
        },
      ],
      par_type_horaire: [
        {
          type_horaire_id: 10,
          type_horaire_code: "AD",
          type_horaire_nom: "Astreinte à domicile",
          type_horaire_couleur: "#fbbf24",
          categorie: "astreinte",
          est_heure_repos: false,
          heures: 10,
          minutes: 600,
          jours: 1,
          creneaux: 1,
        },
        {
          type_horaire_id: 11,
          type_horaire_code: "AS",
          type_horaire_nom: "Astreinte sur site",
          type_horaire_couleur: "#f59e0b",
          categorie: "astreinte",
          est_heure_repos: false,
          heures: 12,
          minutes: 720,
          jours: 1,
          creneaux: 1,
        },
      ],
      totaux: {
        nb_agents: 1,
        heures_travaillees: 11,
        heures_repos: 12,
        heures_astreinte: 22,
        total_heures: 45,
      },
    };

    const originalCreateObjectURL = URL.createObjectURL;
    const originalRevokeObjectURL = URL.revokeObjectURL;
    const revokeObjectURLMock = vi.fn();
    Object.defineProperty(URL, "createObjectURL", {
      value: vi.fn(() => "blob:mock-ast-pdf"),
      configurable: true,
      writable: true,
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      value: revokeObjectURLMock,
      configurable: true,
      writable: true,
    });
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    const { fetchMock, suiviUrls } = setupFetchMock(makeUser(), astreinteResponse);
    const baseImpl = fetchMock.getMockImplementation()!;
    fetchMock.mockImplementation(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/v1/export/pdf")) {
        return new Response(new Blob(["%PDF-1.4"], { type: "application/pdf" }), {
          status: 200,
          headers: {
            "Content-Type": "application/pdf",
            "Content-Disposition": 'attachment; filename="suivi_astreinte.pdf"',
          },
        });
      }
      return baseImpl(input);
    });

    try {
      renderRoute("/suivi");
      const agentPanel = await screen.findByRole("tabpanel", { name: "Par agent" });
      expect(within(agentPanel).getByRole("columnheader", { name: "Astreintes" })).toBeInTheDocument();
      expect(within(agentPanel).getByText("22 h")).toBeInTheDocument();

      // Déplier le détail agent : badge Astreinte visible
      fireEvent.click(
        within(agentPanel).getByRole("button", { name: /Afficher le détail de Jean Dupont/i }),
      );
      expect(within(agentPanel).getAllByText("Astreinte")).toHaveLength(2);

      // Onglet Par équipe : colonne Astreintes + valeur 22 h
      fireEvent.click(screen.getByRole("tab", { name: "Par équipe" }));
      const teamPanel = screen.getByRole("tabpanel", { name: "Par équipe" });
      expect(within(teamPanel).getByRole("columnheader", { name: "Astreintes" })).toBeInTheDocument();
      expect(within(teamPanel).getByText("22 h")).toBeInTheDocument();

      // Onglet Par type horaire : badges Astreinte
      fireEvent.click(screen.getByRole("tab", { name: "Par type horaire" }));
      const typePanel = screen.getByRole("tabpanel", { name: "Par type horaire" });
      expect(within(typePanel).getAllByText("Astreinte")).toHaveLength(2);

      // Filtre Catégorie = astreinte -> envoyé à /suivi/heures et /export/pdf
      fireEvent.change(screen.getByLabelText("Catégorie"), { target: { value: "astreinte" } });
      await waitFor(() => {
        const lastUrl = new URL(suiviUrls[suiviUrls.length - 1], "http://localhost");
        expect(lastUrl.searchParams.get("categorie")).toBe("astreinte");
      });

      fireEvent.click(screen.getByRole("button", { name: /Exporter PDF/i }));
      await waitFor(() => {
        const calledUrls = fetchMock.mock.calls.map(([input]) =>
          typeof input === "string" ? input : input.toString(),
        );
        const exportUrl = calledUrls.find((u) => u.includes("/api/v1/export/pdf"));
        expect(exportUrl).toBeDefined();
        const parsed = new URL(exportUrl!, "http://localhost");
        expect(parsed.searchParams.get("categorie")).toBe("astreinte");
        expect(revokeObjectURLMock).toHaveBeenCalledTimes(1);
      });
    } finally {
      Object.defineProperty(URL, "createObjectURL", {
        value: originalCreateObjectURL,
        configurable: true,
        writable: true,
      });
      Object.defineProperty(URL, "revokeObjectURL", {
        value: originalRevokeObjectURL,
        configurable: true,
        writable: true,
      });
      clickSpy.mockRestore();
    }
  });
});

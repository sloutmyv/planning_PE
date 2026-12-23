import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type { AuthUser, TokenResponse } from "../lib/api";
import type { PlanningMeta } from "../lib/planningApi";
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
        code: "N",
        nom: "Nuit",
        couleur: "#1e293b",
        utilisable_dans_roulement: true,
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
    ],
    default_service_id: 1,
    default_departement_id: 1,
  };
}

function makeSuiviResponse(): SuiviHeuresResponse {
  return {
    periode: { start: "2026-12-01", end: "2026-12-31" },
    seuil_hebdo_heures: 39,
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
        heures_travaillees: 156,
        heures_repos: 12,
        total_heures: 168,
        jours_travailles: 13,
        hs: {
          saisies: 4,
          depassement_hebdo: 2.5,
          total: 6.5,
        },
        compteurs: [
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
        ],
      },
    ],
    par_equipe: [
      {
        equipe_id: 1,
        equipe_nom: "Équipe A",
        nb_agents: 1,
        heures_travaillees: 156,
        heures_repos: 12,
        total_heures: 168,
        hs_total: 6.5,
      },
    ],
    par_type_horaire: [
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
    ],
    totaux: {
      nb_agents: 1,
      heures_travaillees: 156,
      heures_repos: 12,
      total_heures: 168,
      hs_saisies: 4,
      hs_depassement_hebdo: 2.5,
      hs_total: 6.5,
    },
  };
}

function mockJsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function setupFetchMock(user = makeUser()) {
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
    if (url.includes("/suivi/heures")) {
      suiviUrls.push(url);
      return mockJsonResponse(makeSuiviResponse());
    }
    return mockJsonResponse({ detail: `Unhandled ${url}` }, 404);
  });

  vi.stubGlobal("fetch", fetchMock);
  return { fetchMock, suiviUrls };
}

function renderSuiviPage() {
  return render(
    <MemoryRouter initialEntries={["/suivi"]}>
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

describe("SuiviHeuresPage", () => {
  it("charge /suivi, affiche les KPI et permet de basculer entre les 3 onglets", async () => {
    setupFetchMock();
    renderSuiviPage();

    expect(await screen.findByRole("heading", { name: "Suivi des heures" })).toBeInTheDocument();
    expect(await screen.findByText("Saisies : 4 h · Dépassement : 2,5 h")).toBeInTheDocument();
    expect(screen.getAllByText("156 h").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("6,5 h").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("12 h").length).toBeGreaterThanOrEqual(1);

    // Tab 1: Par agent (default)
    expect(screen.getByText("Dupont Jean")).toBeInTheDocument();
    expect(screen.getByText("E1001")).toBeInTheDocument();

    // Tab 2: Par équipe
    fireEvent.click(screen.getByRole("tab", { name: "Par équipe" }));
    expect(screen.getByRole("tabpanel", { name: "Par équipe" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Équipe A" })).toBeInTheDocument();

    // Tab 3: Par type horaire
    fireEvent.click(screen.getByRole("tab", { name: "Par type horaire" }));
    const typePanel = screen.getByRole("tabpanel", { name: "Par type horaire" });
    expect(typePanel).toBeInTheDocument();
    expect(within(typePanel).getByText("JT — Jour Terrain")).toBeInTheDocument();
    expect(within(typePanel).getByText("CA — Congé annuel")).toBeInTheDocument();
    expect(within(typePanel).getByText("Travail")).toBeInTheDocument();
    expect(within(typePanel).getByText("Repos")).toBeInTheDocument();
  });

  it("déplie une ligne agent pour afficher les compteurs par type horaire", async () => {
    setupFetchMock();
    renderSuiviPage();

    const expandButton = await screen.findByRole("button", {
      name: /Afficher le détail de Jean Dupont/i,
    });
    expect(expandButton).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(expandButton);

    expect(expandButton).toHaveAttribute("aria-expanded", "true");
    const agentPanel = screen.getByRole("tabpanel", { name: "Par agent" });
    expect(within(agentPanel).getByText("JT — Jour Terrain")).toBeInTheDocument();
    const caPillLabel = within(agentPanel).getByText("CA — Congé annuel");
    expect(caPillLabel).toBeInTheDocument();
    expect(within(caPillLabel.parentElement!).getByText("Repos")).toBeInTheDocument();
  });

  it("relance la requête API avec les query params attendus lors du changement de filtres", async () => {
    const { suiviUrls } = setupFetchMock();
    renderSuiviPage();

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

    const seuilInput = screen.getByLabelText("Seuil HS (h)");
    fireEvent.change(seuilInput, { target: { value: "35" } });

    await waitFor(() => {
      expect(suiviUrls.some((u) => u.includes("seuil_hebdo_heures=35"))).toBe(true);
    });
  });

  it("déclenche le téléchargement PDF du suivi des heures au clic sur Exporter PDF", async () => {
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
      renderSuiviPage();
      await screen.findByText("Dupont Jean");

      const exportButton = screen.getByRole("button", { name: /Exporter PDF/i });
      fireEvent.click(exportButton);

      await waitFor(() => {
        const calledUrls = fetchMock.mock.calls.map(([input]) =>
          typeof input === "string" ? input : input.toString(),
        );
        expect(
          calledUrls.some(
            (url) => url.includes("/api/v1/export/pdf") && url.includes("type=suivi"),
          ),
        ).toBe(true);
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

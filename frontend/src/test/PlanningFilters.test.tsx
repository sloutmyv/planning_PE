import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type { AuthUser, TokenResponse } from "../lib/api";
import type { PlanningGrid, PlanningMeta } from "../lib/planningApi";
import { shiftReferenceDate } from "../pages/PlanningPage";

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
    equipe_id: 100,
    departement_id: 10,
    service_id: 1,
    ...overrides,
  };
}

function makeMeta(): PlanningMeta {
  return {
    services: [
      { id: 1, code: "PROD", nom: "Production" },
      { id: 2, code: "MAINT", nom: "Maintenance" },
    ],
    departements: [
      { id: 10, code: "CENTRALE", nom: "Centrale", service_id: 1, ordre: 1 },
      { id: 11, code: "QUART", nom: "Quart", service_id: 1, ordre: 2 },
      { id: 20, code: "ELEC", nom: "Électricité", service_id: 2, ordre: 1 },
    ],
    equipes: [
      {
        id: 100,
        nom: "Équipe A",
        departement_id: 10,
        service_id: 1,
        couleur: "#2563eb",
        ordre: 1,
      },
      {
        id: 101,
        nom: "Équipe B",
        departement_id: 11,
        service_id: 1,
        couleur: "#16a34a",
        ordre: 2,
      },
      {
        id: 200,
        nom: "Équipe Elec",
        departement_id: 20,
        service_id: 2,
        couleur: "#d97706",
        ordre: 1,
      },
    ],
    postes: [
      { id: 1, nom: "Chef de quart" },
      { id: 2, nom: "Opérateur" },
    ],
    shift_types: [
      {
        id: 1,
        code: "JT",
        nom: "Jour Terrain",
        couleur: "#0ea5e9",
        utilisable_dans_roulement: true,
      },
      {
        id: 2,
        code: "NUIT",
        nom: "Nuit",
        couleur: "#1e293b",
        utilisable_dans_roulement: true,
      },
    ],
    default_service_id: 1,
    default_departement_id: 10,
  };
}

function makeGrid(overrides: Partial<PlanningGrid> = {}): PlanningGrid {
  return {
    period: "1w",
    reference_date: "2026-12-21",
    period_start: "2026-12-21",
    period_end: "2026-12-27",
    service: { id: 1, code: "PROD", nom: "Production" },
    departement: { id: 10, code: "CENTRALE", nom: "Centrale", service_id: 1, ordre: 1 },
    rows: [
      {
        user_id: 1,
        matricule: "E1001",
        nom: "Dupont",
        prenom: "Jean",
        departement_id: 10,
        departement_nom: "Centrale",
        equipe_id: 100,
        equipe_nom: "Équipe A",
        equipe_couleur: "#2563eb",
        poste_id: 1,
        poste_nom: "Chef de quart",
        poste_ordre: 1,
        can_edit: true,
        n_chambre: null,
        arret_navette: null,
        assignments: [
          {
            id: 101,
            date: "2026-12-21",
            demi_journee: "07-19",
            type_horaire_id: 1,
            type_horaire_code: "JT",
            type_horaire_nom: "Jour Terrain",
            type_horaire_couleur: "#0ea5e9",
            heure_debut: "07:00",
            heure_fin: "19:00",
            statut: "planifie",
            is_manual: false,
            override_reason: null,
            poste_id: 1,
            equipe_id: 100,
          },
          {
            id: 102,
            date: "2026-12-22",
            demi_journee: "19-07",
            type_horaire_id: 2,
            type_horaire_code: "NUIT",
            type_horaire_nom: "Nuit",
            type_horaire_couleur: "#1e293b",
            heure_debut: "19:00",
            heure_fin: "07:00",
            statut: "confirme",
            is_manual: false,
            override_reason: null,
            poste_id: 1,
            equipe_id: 100,
          },
        ],
      },
    ],
    deviations: [],
    ...overrides,
  };
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function mockPlanningApi(user: AuthUser, gridOverrides: Partial<PlanningGrid> = {}) {
  const tokenPayload: TokenResponse = {
    access_token: "token-test",
    token_type: "bearer",
    expires_in: 900,
    user,
  };

  const gridUrls: URL[] = [];

  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const urlStr = typeof input === "string" ? input : input.toString();
    if (urlStr.endsWith("/api/v1/auth/refresh")) {
      return jsonResponse(tokenPayload, 200);
    }
    if (urlStr.endsWith("/api/v1/planning/meta")) {
      return jsonResponse(makeMeta(), 200);
    }
    if (urlStr.includes("/api/v1/planning/departement")) {
      const parsed = new URL(urlStr, "http://localhost");
      gridUrls.push(parsed);
      return jsonResponse(makeGrid(gridOverrides), 200);
    }
    return jsonResponse({ detail: `Unexpected URL: ${urlStr}` }, 500);
  });

  return { gridUrls };
}

function renderAt(initialPath: string) {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("Planning PE — Filtres et navigation", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("calcule correctement le décalage de date UTC-safe", () => {
    expect(shiftReferenceDate("2026-12-21", "1j", 1)).toBe("2026-12-22");
    expect(shiftReferenceDate("2026-12-21", "1j", -1)).toBe("2026-12-20");
    expect(shiftReferenceDate("2026-12-21", "1w", 1)).toBe("2026-12-28");
    expect(shiftReferenceDate("2026-12-21", "1w", -1)).toBe("2026-12-14");
    expect(shiftReferenceDate("2026-01-31", "1m", 1)).toBe("2026-02-28");
    expect(shiftReferenceDate("2026-03-31", "1m", -1)).toBe("2026-02-28");
    expect(shiftReferenceDate("2026-11-30", "3m", 1)).toBe("2027-02-28");
  });

  it("applique un deep link URL aux appels API, aux selects et à highlightTypeHoraireId", async () => {
    const { gridUrls } = mockPlanningApi(makeUser({ role: "admin" }));

    renderAt(
      "/planning?period=1w&date=2026-12-21&service_id=1&departement_id=10&equipe_id=100&type_horaire_id=1",
    );

    const serviceSelect = await screen.findByLabelText("Service");
    await waitFor(() => {
      expect(serviceSelect).toHaveValue("1");
      expect(screen.getByLabelText("Département")).toHaveValue("10");
      expect(screen.getByLabelText("Équipe")).toHaveValue("100");
      expect(screen.getByLabelText("Type horaire")).toHaveValue("1");
    });

    const firstCall = gridUrls[0];
    expect(firstCall.searchParams.get("period")).toBe("1w");
    expect(firstCall.searchParams.get("date")).toBe("2026-12-21");
    expect(firstCall.searchParams.get("service_id")).toBe("1");
    expect(firstCall.searchParams.get("departement_id")).toBe("10");
    expect(firstCall.searchParams.get("equipe_id")).toBe("100");
    expect(firstCall.searchParams.get("type_horaire_id")).toBe("1");

    expect(screen.getByRole("button", { name: "1 sem." })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByText("21/12/2026 → 27/12/2026")).toBeInTheDocument();

    const jtBadge = screen.getByText("JT").closest("span[style]");
    const nuitBadge = screen.getByText("NUIT").closest("span[style]");
    expect(jtBadge).not.toHaveClass("opacity-25");
    expect(nuitBadge).toHaveClass("opacity-25");
  });

  it("recharge la grille au changement de période en conservant les filtres actifs", async () => {
    const { gridUrls } = mockPlanningApi(makeUser({ role: "admin" }));

    renderAt("/planning?period=1m&date=2026-12-21&service_id=1&poste_id=2");

    await screen.findByLabelText("Service");

    fireEvent.click(screen.getByRole("button", { name: "3 mois" }));

    await waitFor(() => {
      const lastCall = gridUrls[gridUrls.length - 1];
      expect(lastCall.searchParams.get("period")).toBe("3m");
      expect(lastCall.searchParams.get("date")).toBe("2026-12-21");
      expect(lastCall.searchParams.get("service_id")).toBe("1");
      expect(lastCall.searchParams.get("poste_id")).toBe("2");
    });

    fireEvent.click(screen.getByRole("button", { name: "1j" }));

    await waitFor(() => {
      const lastCall = gridUrls[gridUrls.length - 1];
      expect(lastCall.searchParams.get("period")).toBe("1j");
      expect(lastCall.searchParams.get("service_id")).toBe("1");
      expect(lastCall.searchParams.get("poste_id")).toBe("2");
    });
  });

  it("navigue avec Période précédente, Période suivante et Aujourd'hui en conservant les filtres", async () => {
    const { gridUrls } = mockPlanningApi(makeUser({ role: "admin" }));

    renderAt("/planning?period=1w&date=2026-12-21&service_id=1");

    await screen.findByLabelText("Service");

    fireEvent.click(screen.getByRole("button", { name: "Période suivante" }));

    await waitFor(() => {
      const lastCall = gridUrls[gridUrls.length - 1];
      expect(lastCall.searchParams.get("date")).toBe("2026-12-28");
      expect(lastCall.searchParams.get("period")).toBe("1w");
      expect(lastCall.searchParams.get("service_id")).toBe("1");
    });

    fireEvent.click(screen.getByRole("button", { name: "Période précédente" }));

    await waitFor(() => {
      const lastCall = gridUrls[gridUrls.length - 1];
      expect(lastCall.searchParams.get("date")).toBe("2026-12-21");
      expect(lastCall.searchParams.get("service_id")).toBe("1");
    });

    fireEvent.click(screen.getByRole("button", { name: "Aujourd'hui" }));

    await waitFor(() => {
      const lastCall = gridUrls[gridUrls.length - 1];
      expect(lastCall.searchParams.get("date")).toBeNull();
      expect(lastCall.searchParams.get("period")).toBe("1w");
      expect(lastCall.searchParams.get("service_id")).toBe("1");
    });
  });

  it("applique la réinitialisation en cascade et le bouton Réinitialiser", async () => {
    const { gridUrls } = mockPlanningApi(makeUser({ role: "admin" }));

    renderAt(
      "/planning?period=1w&date=2026-12-21&service_id=1&departement_id=10&equipe_id=100&poste_id=1",
    );

    const serviceSelect = await screen.findByLabelText("Service");
    await waitFor(() => {
      expect(serviceSelect).toHaveValue("1");
      expect(screen.getByLabelText("Département")).toHaveValue("10");
      expect(screen.getByLabelText("Équipe")).toHaveValue("100");
    });

    fireEvent.change(screen.getByLabelText("Département"), { target: { value: "11" } });

    await waitFor(() => {
      const lastCall = gridUrls[gridUrls.length - 1];
      expect(lastCall.searchParams.get("departement_id")).toBe("11");
      expect(lastCall.searchParams.get("equipe_id")).toBeNull();
      expect(lastCall.searchParams.get("service_id")).toBe("1");
    });

    fireEvent.change(serviceSelect, { target: { value: "2" } });

    await waitFor(() => {
      const lastCall = gridUrls[gridUrls.length - 1];
      expect(lastCall.searchParams.get("service_id")).toBe("2");
      expect(lastCall.searchParams.get("departement_id")).toBeNull();
      expect(lastCall.searchParams.get("equipe_id")).toBeNull();
      expect(lastCall.searchParams.get("poste_id")).toBe("1");
    });

    fireEvent.click(screen.getByRole("button", { name: "Réinitialiser" }));

    await waitFor(() => {
      const lastCall = gridUrls[gridUrls.length - 1];
      expect(lastCall.searchParams.get("period")).toBe("1w");
      expect(lastCall.searchParams.get("date")).toBe("2026-12-21");
      expect(lastCall.searchParams.get("service_id")).toBeNull();
      expect(lastCall.searchParams.get("departement_id")).toBeNull();
      expect(lastCall.searchParams.get("equipe_id")).toBeNull();
      expect(lastCall.searchParams.get("poste_id")).toBeNull();
      expect(lastCall.searchParams.get("type_horaire_id")).toBeNull();
    });

    expect(screen.queryByRole("button", { name: "Réinitialiser" })).not.toBeInTheDocument();
  });

  it("permet de replier et déplier la barre Filtres via aria-expanded", async () => {
    mockPlanningApi(makeUser({ role: "admin" }));

    renderAt("/planning?service_id=1");

    const toggleButton = await screen.findByRole("button", { name: /Filtres/i });
    expect(toggleButton).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByLabelText("Service")).toBeInTheDocument();

    fireEvent.click(toggleButton);
    expect(toggleButton).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByLabelText("Service")).not.toBeInTheDocument();

    fireEvent.click(toggleButton);
    expect(toggleButton).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByLabelText("Service")).toBeInTheDocument();
  });

  it("affiche Service en badge lecture seule pour un non-admin", async () => {
    mockPlanningApi(
      makeUser({
        id: 2,
        matricule: "E2002",
        role: "agent",
        acces_planning: "lecture_seul",
      }),
    );

    renderAt("/planning");

    expect(await screen.findByLabelText("Département")).toBeInTheDocument();
    expect(screen.queryByLabelText("Service")).not.toBeInTheDocument();
    expect(screen.getAllByText("Production").length).toBeGreaterThan(0);
  });
});

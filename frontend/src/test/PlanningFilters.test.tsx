import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type { AuthUser, TokenResponse } from "../lib/api";
import type { PlanningGrid, PlanningMeta } from "../lib/planningApi";
import { countRangeDays, getRangeForPreset, shiftRange } from "../lib/periodRange";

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
    agents: [
      {
        id: 1,
        matricule: "E1001",
        nom: "Dupont",
        prenom: "Jean",
        service_id: 1,
        departement_id: 10,
        equipe_id: 100,
        can_edit: true,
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
    if (urlStr.includes("/api/v1/transport")) {
      return jsonResponse([], 200);
    }
    if (urlStr.includes("/api/v1/base-vie/mises-a-blanc")) {
      return jsonResponse([], 200);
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

  it("calcule et décale correctement les plages via periodRange", () => {
    expect(getRangeForPreset("day", new Date(2026, 11, 21))).toEqual({
      start: "2026-12-21",
      end: "2026-12-21",
    });
    expect(getRangeForPreset("week", new Date(2026, 11, 23))).toEqual({
      start: "2026-12-21",
      end: "2026-12-27",
    });
    expect(getRangeForPreset("month", new Date(2026, 0, 26))).toEqual({
      start: "2026-01-01",
      end: "2026-01-31",
    });
    expect(getRangeForPreset("quarter", new Date(2026, 1, 10))).toEqual({
      start: "2026-01-01",
      end: "2026-03-31",
    });
    expect(getRangeForPreset("year", new Date(2024, 5, 15))).toEqual({
      start: "2024-01-01",
      end: "2024-12-31",
    });

    expect(shiftRange("day", "2026-12-21", "2026-12-21", 1)).toEqual({
      start: "2026-12-22",
      end: "2026-12-22",
    });
    expect(shiftRange("week", "2026-12-21", "2026-12-27", 1)).toEqual({
      start: "2026-12-28",
      end: "2027-01-03",
    });
    expect(shiftRange("month", "2026-01-01", "2026-01-31", 1)).toEqual({
      start: "2026-02-01",
      end: "2026-02-28",
    });
    expect(shiftRange("quarter", "2026-10-01", "2026-12-31", 1)).toEqual({
      start: "2027-01-01",
      end: "2027-03-31",
    });
    expect(shiftRange("year", "2026-01-01", "2026-12-31", -1)).toEqual({
      start: "2025-01-01",
      end: "2025-12-31",
    });
    expect(shiftRange("custom", "2026-03-10", "2026-03-14", 1)).toEqual({
      start: "2026-03-15",
      end: "2026-03-19",
    });

    expect(countRangeDays("2024-01-01", "2024-12-31")).toBe(366);
    expect(countRangeDays("2026-04-10", "2026-04-01")).toBeNull();
  });

  it("applique un deep link URL legacy aux appels API, aux selects et à highlightTypeHoraireId", async () => {
    const { gridUrls } = mockPlanningApi(makeUser({ role: "admin" }));

    renderAt(
      "/planning?period=1w&date=2026-12-21&service_id=1&departement_id=10&equipe_id=100&type_horaire_id=1",
    );

    const serviceSelect = await screen.findByLabelText("Service");
    const filtersToggle = screen.getByRole("button", { name: /Filtres/i });
    expect(filtersToggle).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(filtersToggle);

    await waitFor(() => {
      expect(serviceSelect).toHaveValue("1");
      expect(screen.getByLabelText("Département")).toHaveValue("10");
      expect(screen.getByLabelText("Équipe")).toHaveValue("100");
      expect(screen.getByLabelText("Type horaire")).toHaveValue("1");
    });

    const firstCall = gridUrls[0];
    expect(firstCall.searchParams.get("period")).toBe("1w");
    expect(firstCall.searchParams.get("start_date")).toBe("2026-12-21");
    expect(firstCall.searchParams.get("end_date")).toBe("2026-12-27");
    expect(firstCall.searchParams.get("service_id")).toBe("1");
    expect(firstCall.searchParams.get("departement_id")).toBe("10");
    expect(firstCall.searchParams.get("equipe_id")).toBe("100");
    expect(firstCall.searchParams.get("type_horaire_id")).toBe("1");

    expect(screen.getByRole("button", { name: "Semaine" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByLabelText("Du")).toHaveValue("2026-12-21");
    expect(screen.getByLabelText("Au")).toHaveValue("2026-12-27");

    const jtBadge = screen.getByText("JT").closest("span[style]");
    const nuitBadge = screen.getByText("NUIT").closest("span[style]");
    expect(jtBadge).not.toHaveClass("opacity-25");
    expect(nuitBadge).toHaveClass("opacity-25");
  });

  it("recharge la grille au changement de granularité en conservant les filtres actifs", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 11, 21, 12, 0, 0));
    try {
      const { gridUrls } = mockPlanningApi(makeUser({ role: "admin" }));

      renderAt("/planning?period=1m&date=2026-12-21&service_id=1&poste_id=2");

      await screen.findByLabelText("Service");

      fireEvent.click(screen.getByRole("button", { name: "Trimestre" }));

      await waitFor(() => {
        const lastCall = gridUrls[gridUrls.length - 1];
        expect(lastCall.searchParams.get("period")).toBe("3m");
        expect(lastCall.searchParams.get("start_date")).toBe("2026-10-01");
        expect(lastCall.searchParams.get("end_date")).toBe("2026-12-31");
        expect(lastCall.searchParams.get("service_id")).toBe("1");
        expect(lastCall.searchParams.get("poste_id")).toBe("2");
      });

      fireEvent.click(screen.getByRole("button", { name: "Année" }));

      await waitFor(() => {
        const lastCall = gridUrls[gridUrls.length - 1];
        expect(lastCall.searchParams.get("period")).toBe("1y");
        expect(lastCall.searchParams.get("start_date")).toBe("2026-01-01");
        expect(lastCall.searchParams.get("end_date")).toBe("2026-12-31");
        expect(lastCall.searchParams.get("service_id")).toBe("1");
        expect(lastCall.searchParams.get("poste_id")).toBe("2");
      });

      fireEvent.click(screen.getByRole("button", { name: "Jour" }));

      await waitFor(() => {
        const lastCall = gridUrls[gridUrls.length - 1];
        expect(lastCall.searchParams.get("period")).toBe("1j");
        expect(lastCall.searchParams.get("start_date")).toBe("2026-12-21");
        expect(lastCall.searchParams.get("end_date")).toBe("2026-12-21");
        expect(lastCall.searchParams.get("service_id")).toBe("1");
        expect(lastCall.searchParams.get("poste_id")).toBe("2");
      });
    } finally {
      vi.useRealTimers();
    }
  });

  it("navigue avec Période précédente et Période suivante en conservant les filtres", async () => {
    const { gridUrls } = mockPlanningApi(makeUser({ role: "admin" }));

    renderAt("/planning?period=1w&date=2026-12-21&service_id=1");

    await screen.findByLabelText("Service");

    fireEvent.click(screen.getByRole("button", { name: "Période suivante" }));

    await waitFor(() => {
      const lastCall = gridUrls[gridUrls.length - 1];
      expect(lastCall.searchParams.get("start_date")).toBe("2026-12-28");
      expect(lastCall.searchParams.get("end_date")).toBe("2027-01-03");
      expect(lastCall.searchParams.get("period")).toBe("1w");
      expect(lastCall.searchParams.get("service_id")).toBe("1");
    });

    fireEvent.click(screen.getByRole("button", { name: "Période précédente" }));

    await waitFor(() => {
      const lastCall = gridUrls[gridUrls.length - 1];
      expect(lastCall.searchParams.get("start_date")).toBe("2026-12-21");
      expect(lastCall.searchParams.get("end_date")).toBe("2026-12-27");
      expect(lastCall.searchParams.get("service_id")).toBe("1");
    });

    expect(screen.queryByRole("button", { name: "Aujourd'hui" })).not.toBeInTheDocument();
  });

  it("gère le deep link custom, la saisie manuelle Du/Au, le décalage exact et bloque les plages invalides", async () => {
    const { gridUrls } = mockPlanningApi(makeUser({ role: "admin" }));

    renderAt("/planning?period=custom&start_date=2026-03-10&end_date=2026-03-20&service_id=1");

    await screen.findByLabelText("Service");
    const startInput = screen.getByLabelText("Du");
    const endInput = screen.getByLabelText("Au");
    const prevBtn = screen.getByRole("button", { name: "Période précédente" });
    const nextBtn = screen.getByRole("button", { name: "Période suivante" });

    expect(screen.getByText("Personnalisée")).toBeInTheDocument();
    expect(startInput).toHaveValue("2026-03-10");
    expect(endInput).toHaveValue("2026-03-20");
    expect(gridUrls[0].searchParams.get("period")).toBe("custom");
    expect(gridUrls[0].searchParams.get("start_date")).toBe("2026-03-10");
    expect(gridUrls[0].searchParams.get("end_date")).toBe("2026-03-20");

    // Décalage exact de 11 jours inclus (2026-03-10..2026-03-20 -> 2026-03-21..2026-03-31)
    fireEvent.click(nextBtn);
    await waitFor(() => {
      const lastCall = gridUrls[gridUrls.length - 1];
      expect(lastCall.searchParams.get("start_date")).toBe("2026-03-21");
      expect(lastCall.searchParams.get("end_date")).toBe("2026-03-31");
    });

    // Plage inversée : désactive les flèches et n'appelle pas l'API
    const callsBeforeInvalid = gridUrls.length;
    fireEvent.change(endInput, { target: { value: "2026-03-05" } });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "La date de fin doit être postérieure ou égale à la date de début.",
    );
    expect(prevBtn).toBeDisabled();
    expect(nextBtn).toBeDisabled();
    expect(gridUrls.length).toBe(callsBeforeInvalid);

    // Plage > 366 jours : désactive les flèches et n'appelle pas l'API
    fireEvent.change(endInput, { target: { value: "2027-06-01" } });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "La période affichée ne peut pas dépasser 366 jours.",
    );
    expect(prevBtn).toBeDisabled();
    expect(nextBtn).toBeDisabled();
    expect(gridUrls.length).toBe(callsBeforeInvalid);
  });

  it("applique la réinitialisation en cascade et le bouton Réinitialiser", async () => {
    const { gridUrls } = mockPlanningApi(makeUser({ role: "admin" }));

    renderAt(
      "/planning?period=1w&date=2026-12-21&service_id=1&departement_id=10&equipe_id=100&poste_id=1",
    );

    const serviceSelect = await screen.findByLabelText("Service");
    fireEvent.click(screen.getByRole("button", { name: /Filtres/i }));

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
      expect(lastCall.searchParams.get("start_date")).toBe("2026-12-21");
      expect(lastCall.searchParams.get("end_date")).toBe("2026-12-27");
      expect(lastCall.searchParams.get("service_id")).toBeNull();
      expect(lastCall.searchParams.get("departement_id")).toBeNull();
      expect(lastCall.searchParams.get("equipe_id")).toBeNull();
      expect(lastCall.searchParams.get("poste_id")).toBeNull();
      expect(lastCall.searchParams.get("type_horaire_id")).toBeNull();
    });

    expect(screen.queryByRole("button", { name: "Réinitialiser" })).not.toBeInTheDocument();
  });

  it("masque les filtres par défaut et permet de déplier la barre 1 ligne avec Type de planning", async () => {
    mockPlanningApi(makeUser({ role: "admin" }));

    renderAt("/planning?service_id=1");

    const toggleButton = await screen.findByRole("button", { name: /Filtres/i });
    expect(toggleButton).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByLabelText("Type de planning")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Service")).toBeInTheDocument();

    fireEvent.click(toggleButton);
    expect(toggleButton).toHaveAttribute("aria-expanded", "true");
    const viewModeSelect = screen.getByLabelText("Type de planning");
    expect(viewModeSelect).toHaveValue("planning");
    expect(
      within(viewModeSelect).queryByRole("option", { name: /Planning transport/i }),
    ).not.toBeInTheDocument();

    fireEvent.change(viewModeSelect, { target: { value: "base_vie" } });
    expect(
      await screen.findByRole("region", { name: "Planning mise à blanc" }),
    ).toBeInTheDocument();

    fireEvent.change(viewModeSelect, { target: { value: "planning" } });
    expect(
      screen.queryByRole("region", { name: "Planning mise à blanc" }),
    ).not.toBeInTheDocument();

    fireEvent.click(toggleButton);
    expect(toggleButton).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByLabelText("Type de planning")).not.toBeInTheDocument();
  });

  it("permet à l'admin de faire défiler les services avec Service précédent / suivant dans le header et affiche l'indicateur dans la toolbar", async () => {
    const { gridUrls } = mockPlanningApi(makeUser({ role: "admin" }));

    renderAt("/planning");

    const serviceSelect = await screen.findByLabelText("Service");
    expect(serviceSelect).toHaveValue("");

    const header = screen.getByRole("banner");
    expect(header).toContainElement(serviceSelect);
    expect(header).toContainElement(screen.getByRole("button", { name: "Service précédent" }));
    expect(header).toContainElement(screen.getByRole("button", { name: "Service suivant" }));

    const toolbar = screen.getByRole("region", { name: "Navigation et filtres du planning" });
    const indicator = screen.getByTestId("service-indicator");
    expect(toolbar).toContainElement(indicator);
    expect(indicator).toHaveTextContent("Tous les services");

    fireEvent.click(screen.getByRole("button", { name: "Service suivant" }));
    await waitFor(() => {
      expect(serviceSelect).toHaveValue("1");
      expect(indicator).toHaveTextContent("Production");
      expect(gridUrls[gridUrls.length - 1].searchParams.get("service_id")).toBe("1");
    });

    fireEvent.click(screen.getByRole("button", { name: "Service suivant" }));
    await waitFor(() => {
      expect(serviceSelect).toHaveValue("2");
      expect(indicator).toHaveTextContent("Maintenance");
      expect(gridUrls[gridUrls.length - 1].searchParams.get("service_id")).toBe("2");
    });

    fireEvent.click(screen.getByRole("button", { name: "Service précédent" }));
    await waitFor(() => {
      expect(serviceSelect).toHaveValue("1");
      expect(indicator).toHaveTextContent("Production");
    });
  });

  it("ouvre AddSlotModal via Ajouter → Un créneau (POST /assignments/bulk mode continuous) et masque le bouton pour agent", async () => {
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: makeUser({ role: "admin" }),
    };

    let bulkBody: Record<string, unknown> | null = null;
    let gridCalls = 0;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const urlStr = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      if (urlStr.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (urlStr.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta(), 200);
      }
      if (urlStr.includes("/api/v1/planning/departement")) {
        gridCalls += 1;
        return jsonResponse(makeGrid(), 200);
      }
      if (urlStr.endsWith("/api/v1/assignments/bulk") && method === "POST") {
        bulkBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        return jsonResponse({ created: 1, updated: 0, skipped: 0, assignments: [] }, 201);
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${urlStr}` }, 500);
    });

    const { unmount } = renderAt("/planning");

    const addBtn = await screen.findByRole("button", { name: "Ajouter" });
    fireEvent.click(addBtn);

    expect(screen.getByRole("menuitem", { name: "Une navette" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("menuitem", { name: "Un créneau" }));

    expect(await screen.findByRole("dialog", { name: "Ajouter un créneau" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Demi-journée")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Heure début")).toHaveValue("07:00");
    expect(screen.getByLabelText("Heure fin")).toHaveValue("19:00");

    fireEvent.change(screen.getByLabelText("Agent"), { target: { value: "1" } });
    fireEvent.change(screen.getByLabelText("Date début"), { target: { value: "2026-12-21" } });
    fireEvent.change(screen.getByLabelText("Heure début"), { target: { value: "08:00" } });
    fireEvent.change(screen.getByLabelText("Date fin"), { target: { value: "2026-12-22" } });
    fireEvent.change(screen.getByLabelText("Heure fin"), { target: { value: "18:00" } });
    fireEvent.change(screen.getByLabelText("Type d'horaire"), { target: { value: "1" } });
    fireEvent.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    expect(bulkBody).toMatchObject({
      user_id: 1,
      date_debut: "2026-12-21",
      date_fin: "2026-12-22",
      heure_debut: "08:00",
      heure_fin: "18:00",
      type_horaire_id: 1,
      ecraser_existants: false,
      mode: "continuous",
    });
    expect(gridCalls).toBeGreaterThanOrEqual(2);

    unmount();

    mockPlanningApi(
      makeUser({
        id: 2,
        matricule: "E2002",
        role: "agent",
        acces_planning: "lecture_seul",
      }),
    );
    renderAt("/planning");
    await screen.findByRole("button", { name: /Filtres/i });
    expect(screen.queryByRole("button", { name: "Ajouter" })).not.toBeInTheDocument();
  });

  it("affiche Service en indicateur lecture seule dans la toolbar pour un non-admin", async () => {
    mockPlanningApi(
      makeUser({
        id: 2,
        matricule: "E2002",
        role: "agent",
        acces_planning: "lecture_seul",
      }),
    );

    renderAt("/planning");

    const filtersToggle = await screen.findByRole("button", { name: /Filtres/i });
    fireEvent.click(filtersToggle);

    expect(await screen.findByLabelText("Département")).toBeInTheDocument();
    expect(screen.queryByLabelText("Service")).not.toBeInTheDocument();
    expect(screen.getByTestId("service-indicator")).toHaveTextContent("Production");
  });
});

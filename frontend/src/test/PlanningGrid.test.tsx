import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type { AuthUser, TokenResponse } from "../lib/api";
import type { PlanningGrid, PlanningMeta } from "../lib/planningApi";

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
    ],
    postes: [{ id: 1, nom: "Chef de quart" }],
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
    default_departement_id: 1,
  };
}

function makeGrid(overrides: Partial<PlanningGrid> = {}): PlanningGrid {
  return {
    period: "1m",
    reference_date: "2026-12-01",
    period_start: "2026-12-01",
    period_end: "2026-12-03",
    service: { id: 1, code: "PROD", nom: "Production" },
    departement: { id: 1, code: "CENTRALE", nom: "Centrale", service_id: 1, ordre: 1 },
    rows: [
      {
        user_id: 1,
        matricule: "E1001",
        nom: "Dupont",
        prenom: "Jean",
        departement_id: 1,
        departement_nom: "Centrale",
        equipe_id: 1,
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
            date: "2026-12-01",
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
            equipe_id: 1,
          },
          {
            id: 102,
            date: "2026-12-02",
            demi_journee: "19-07",
            type_horaire_id: 2,
            type_horaire_code: "NUIT",
            type_horaire_nom: "Nuit",
            type_horaire_couleur: "#1e293b",
            heure_debut: "19:00",
            heure_fin: "07:00",
            statut: "confirme",
            is_manual: true,
            override_reason: "Remplacement",
            poste_id: 1,
            equipe_id: 1,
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

function renderPlanning() {
  return render(
    <MemoryRouter initialEntries={["/planning"]}>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("Planning PE — Grille planning basique", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("charge /planning via /planning/meta et /planning/departement sans appeler /admin/*", async () => {
    const adminUser = makeUser({ role: "admin" });
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: adminUser,
    };

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (url.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta(), 200);
      }
      if (url.includes("/api/v1/planning/departement")) {
        return jsonResponse(makeGrid(), 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
    });

    renderPlanning();

    expect(await screen.findByRole("columnheader", { name: "Département" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Équipe" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Poste" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Agent" })).toBeInTheDocument();

    expect(screen.getByText("Mar 01/12/26")).toBeInTheDocument();
    expect(screen.getByText("Mer 02/12/26")).toBeInTheDocument();
    expect(screen.getByText("Jeu 03/12/26")).toBeInTheDocument();

    const daySlots = screen.getAllByTitle("07-19");
    const nightSlots = screen.getAllByTitle("19-07");
    expect(daySlots).toHaveLength(3);
    expect(nightSlots).toHaveLength(3);
    expect(daySlots[0]).toHaveTextContent("J");
    expect(nightSlots[0]).toHaveTextContent("N");

    const jtBadge = screen.getByText("JT").closest("span[style]");
    const nuitBadge = screen.getByText("NUIT").closest("span[style]");
    expect(jtBadge).toHaveStyle({ backgroundColor: "rgb(14, 165, 233)" });
    expect(nuitBadge).toHaveStyle({ backgroundColor: "rgb(30, 41, 59)" });

    expect(screen.getByRole("link", { name: /Administration/i })).toHaveAttribute("href", "/admin");

    await waitFor(() => {
      const calledUrls = fetchMock.mock.calls.map(([input]) =>
        typeof input === "string" ? input : input.toString(),
      );
      expect(calledUrls.some((url) => url.includes("/api/v1/planning/meta"))).toBe(true);
      expect(calledUrls.some((url) => url.includes("/api/v1/planning/departement"))).toBe(true);
      expect(calledUrls.some((url) => url.includes("/api/v1/admin/"))).toBe(false);
    });
  });

  it("masque le lien Administration pour un utilisateur agent", async () => {
    const agentUser = makeUser({
      id: 2,
      matricule: "E2002",
      nom: "Bernard",
      prenom: "Luc",
      role: "agent",
      acces_planning: "lecture_seul",
    });
    const tokenPayload: TokenResponse = {
      access_token: "token-agent",
      token_type: "bearer",
      expires_in: 900,
      user: agentUser,
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (url.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta(), 200);
      }
      if (url.includes("/api/v1/planning/departement")) {
        return jsonResponse(makeGrid(), 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
    });

    renderPlanning();

    expect(await screen.findByText("Luc Bernard")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Administration/i })).not.toBeInTheDocument();
  });

  it("affiche un état vide propre lorsque rows est vide", async () => {
    const agentUser = makeUser({ role: "agent", acces_planning: "lecture_seul" });
    const tokenPayload: TokenResponse = {
      access_token: "token-empty",
      token_type: "bearer",
      expires_in: 900,
      user: agentUser,
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (url.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta(), 200);
      }
      if (url.includes("/api/v1/planning/departement")) {
        return jsonResponse(makeGrid({ rows: [] }), 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
    });

    renderPlanning();

    expect(await screen.findByText("Aucun agent à afficher")).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Département" })).not.toBeInTheDocument();
  });

  it("détecte un conflit CONFLICT_REST_MIN, permet le forçage justifié et met à jour le badge sans recharger la grille", async () => {
    const managerUser = makeUser({
      role: "manager",
      acces_planning: "ecriture_equipe",
    });
    const tokenPayload: TokenResponse = {
      access_token: "token-manager",
      token_type: "bearer",
      expires_in: 900,
      user: managerUser,
    };

    let gridCallCount = 0;
    let putBody: Record<string, unknown> | null = null;

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (url.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta(), 200);
      }
      if (url.includes("/api/v1/planning/departement")) {
        gridCallCount += 1;
        return jsonResponse(makeGrid(), 200);
      }
      if (url.endsWith("/api/v1/assignments/check") && method === "POST") {
        const body = JSON.parse(String(init?.body ?? "{}")) as { type_horaire_id?: number };
        if (body.type_horaire_id === 2) {
          return jsonResponse(
            {
              has_conflicts: true,
              conflicts: [
                {
                  code: "CONFLICT_REST_MIN",
                  detail: "Repos minimum de 11h non respecté",
                  context: { min_rest_hours: 11 },
                },
              ],
            },
            200,
          );
        }
        return jsonResponse({ has_conflicts: false, conflicts: [] }, 200);
      }
      if (url.includes("/api/v1/planning/deviations") && method === "GET") {
        return jsonResponse([], 200);
      }
      if (url.endsWith("/api/v1/assignments/101") && method === "PUT") {
        putBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        return jsonResponse(
          {
            id: 101,
            user_id: 1,
            date: "2026-12-01",
            demi_journee: "07-19",
            type_horaire_id: 2,
            type_horaire_code: "NUIT",
            type_horaire_nom: "Nuit",
            type_horaire_couleur: "#1e293b",
            heure_debut: "07:00",
            heure_fin: "19:00",
            statut: "planifie",
            is_manual: true,
            override_reason: "Besoin opérationnel urgent",
            poste_id: 1,
            equipe_id: 1,
          },
          200,
        );
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    renderPlanning();

    const cellButton = await screen.findByRole("button", {
      name: "Jean Dupont - 01/12/2026 - 07-19 - JT",
    });
    expect(gridCallCount).toBe(1);

    fireEvent.click(cellButton);

    expect(await screen.findByRole("dialog", { name: "Modifier le créneau" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Statut")).not.toBeInTheDocument();

    const typeSelect = screen.getByLabelText("Type d'horaire");
    fireEvent.change(typeSelect, { target: { value: "2" } });

    expect(await screen.findByText("Repos minimum de 11h non respecté")).toBeInTheDocument();

    const saveButton = screen.getByRole("button", { name: "Enregistrer" });
    expect(saveButton).toBeDisabled();

    fireEvent.click(screen.getByLabelText("Forcer l'affectation"));
    expect(saveButton).toBeDisabled();

    const reasonInput = screen.getByLabelText(/Justification/i);
    fireEvent.change(reasonInput, { target: { value: "Besoin opérationnel urgent" } });
    expect(saveButton).not.toBeDisabled();

    fireEvent.click(saveButton);

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    expect(putBody).toMatchObject({
      type_horaire_id: 2,
      override: true,
      override_reason: "Besoin opérationnel urgent",
    });

    expect(
      screen.getByRole("button", { name: "Jean Dupont - 01/12/2026 - 07-19 - NUIT" }),
    ).toBeInTheDocument();
    expect(gridCallCount).toBe(1);

    const calledUrls = fetchMock.mock.calls.map(([input]) =>
      typeof input === "string" ? input : input.toString(),
    );
    expect(calledUrls.some((url) => url.endsWith("/api/v1/assignments/check"))).toBe(true);
    expect(calledUrls.some((url) => url.endsWith("/api/v1/assignments/101"))).toBe(true);
  });

  it("supprime un créneau existant et vide immédiatement la cellule", async () => {
    const adminUser = makeUser({ role: "admin" });
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: adminUser,
    };

    let deleteCalled = false;
    let gridCallCount = 0;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (url.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta(), 200);
      }
      if (url.includes("/api/v1/planning/departement")) {
        gridCallCount += 1;
        return jsonResponse(makeGrid(), 200);
      }
      if (url.endsWith("/api/v1/assignments/check") && method === "POST") {
        return jsonResponse({ has_conflicts: false, conflicts: [] }, 200);
      }
      if (url.includes("/api/v1/planning/deviations") && method === "GET") {
        return jsonResponse([], 200);
      }
      if (url.endsWith("/api/v1/assignments/101") && method === "DELETE") {
        deleteCalled = true;
        return new Response(null, { status: 204 });
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    renderPlanning();

    const cellButton = await screen.findByRole("button", {
      name: "Jean Dupont - 01/12/2026 - 07-19 - JT",
    });
    fireEvent.click(cellButton);

    const deleteButton = await screen.findByRole("button", { name: "Supprimer le créneau" });
    fireEvent.click(deleteButton);

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    expect(deleteCalled).toBe(true);
    expect(
      screen.getByRole("button", { name: "Jean Dupont - 01/12/2026 - 07-19 - Vide" }),
    ).toBeInTheDocument();
    expect(gridCallCount).toBe(1);
  });

  it("affiche la modale en lecture seule pour une cellule avec can_edit: false", async () => {
    const agentUser = makeUser({
      id: 2,
      matricule: "E2002",
      nom: "Bernard",
      prenom: "Luc",
      role: "agent",
      acces_planning: "lecture_seul",
    });
    const tokenPayload: TokenResponse = {
      access_token: "token-agent",
      token_type: "bearer",
      expires_in: 900,
      user: agentUser,
    };

    const readOnlyGrid = makeGrid();
    readOnlyGrid.rows[0].can_edit = false;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (url.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta(), 200);
      }
      if (url.includes("/api/v1/planning/departement")) {
        return jsonResponse(readOnlyGrid, 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
    });

    renderPlanning();

    const cellButton = await screen.findByRole("button", {
      name: "Jean Dupont - 02/12/2026 - 19-07 - NUIT",
    });
    fireEvent.click(cellButton);

    const dialog = await screen.findByRole("dialog", { name: "Détail du créneau" });
    expect(within(dialog).getByText("NUIT — Nuit")).toBeInTheDocument();
    expect(within(dialog).getByText("Modification manuelle")).toBeInTheDocument();
    expect(within(dialog).getByText("Remplacement")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Fermer" })).toBeInTheDocument();
    expect(
      within(dialog).queryByRole("button", { name: "Enregistrer" }),
    ).not.toBeInTheDocument();
    expect(
      within(dialog).queryByRole("button", { name: "Supprimer le créneau" }),
    ).not.toBeInTheDocument();
  });

  it("affiche les indicateurs rouges sur l'agent et les journées impactées (jour et semaine)", async () => {
    const adminUser = makeUser({ role: "admin" });
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: adminUser,
    };

    const gridWithDeviations = makeGrid({
      deviations: [
        {
          user_id: 1,
          date: "2026-12-01",
          regle: "REST_MIN",
          libelle: "Repos minimum",
          detail: "Repos de 8h au lieu de 11h minimum",
          scope: "jour",
          week_start: null,
          week_end: null,
        },
        {
          user_id: 1,
          date: "2026-12-02",
          regle: "MAX_HOURS_WEEK",
          libelle: "Plafond hebdomadaire",
          detail: "48h planifiées sur la semaine (max 44h)",
          scope: "semaine",
          week_start: "2026-12-02",
          week_end: "2026-12-03",
        },
      ],
    });

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (url.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta(), 200);
      }
      if (url.includes("/api/v1/planning/departement")) {
        return jsonResponse(gridWithDeviations, 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
    });

    renderPlanning();

    const agentIndicator = await screen.findByRole("button", {
      name: "Alertes pour Jean Dupont",
    });
    expect(agentIndicator).toBeInTheDocument();

    expect(
      screen.getByRole("button", { name: "Alertes du 01/12/2026 pour Jean Dupont" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Alertes du 02/12/2026 pour Jean Dupont" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Alertes du 03/12/2026 pour Jean Dupont" }),
    ).toBeInTheDocument();
  });

  it("affiche le détail des déviations au survol et au clic puis ferme avec Escape", async () => {
    const adminUser = makeUser({ role: "admin" });
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: adminUser,
    };

    const gridWithDeviations = makeGrid({
      deviations: [
        {
          user_id: 1,
          date: "2026-12-01",
          regle: "REST_MIN",
          libelle: "Repos minimum",
          detail: "Repos de 8h au lieu de 11h minimum",
          scope: "jour",
          week_start: null,
          week_end: null,
        },
      ],
    });

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (url.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta(), 200);
      }
      if (url.includes("/api/v1/planning/departement")) {
        return jsonResponse(gridWithDeviations, 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
    });

    renderPlanning();

    const dayIndicator = await screen.findByRole("button", {
      name: "Alertes du 01/12/2026 pour Jean Dupont",
    });

    // Survol
    fireEvent.mouseEnter(dayIndicator);
    const hoverTooltip = screen.getByRole("tooltip");
    expect(within(hoverTooltip).getByText("Repos minimum")).toBeInTheDocument();
    expect(
      within(hoverTooltip).getByText("Repos de 8h au lieu de 11h minimum"),
    ).toBeInTheDocument();

    fireEvent.mouseLeave(dayIndicator);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();

    // Clic persistant + fermeture avec Escape
    fireEvent.click(dayIndicator);
    expect(dayIndicator).toHaveAttribute("aria-expanded", "true");
    const clickTooltip = screen.getByRole("tooltip");
    expect(within(clickTooltip).getByText("Repos minimum")).toBeInTheDocument();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    expect(dayIndicator).toHaveAttribute("aria-expanded", "false");
  });

  it("met à jour immédiatement les indicateurs via /planning/deviations après sauvegarde sans recharger la grille", async () => {
    const adminUser = makeUser({ role: "admin" });
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: adminUser,
    };

    let gridCallCount = 0;
    let deviationsCallUrl: string | null = null;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (url.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta(), 200);
      }
      if (url.includes("/api/v1/planning/departement")) {
        gridCallCount += 1;
        return jsonResponse(makeGrid({ deviations: [] }), 200);
      }
      if (url.endsWith("/api/v1/assignments/check") && method === "POST") {
        return jsonResponse({ has_conflicts: false, conflicts: [] }, 200);
      }
      if (url.endsWith("/api/v1/assignments/101") && method === "PUT") {
        return jsonResponse(
          {
            id: 101,
            user_id: 1,
            date: "2026-12-01",
            demi_journee: "07-19",
            type_horaire_id: 2,
            type_horaire_code: "NUIT",
            type_horaire_nom: "Nuit",
            type_horaire_couleur: "#1e293b",
            heure_debut: "07:00",
            heure_fin: "19:00",
            statut: "planifie",
            is_manual: true,
            override_reason: null,
            poste_id: 1,
            equipe_id: 1,
          },
          200,
        );
      }
      if (url.includes("/api/v1/planning/deviations") && method === "GET") {
        deviationsCallUrl = url;
        return jsonResponse(
          [
            {
              user_id: 1,
              date: "2026-12-01",
              regle: "REST_MIN",
              libelle: "Repos insuffisant",
              detail: "Moins de 11h entre deux postes",
              scope: "jour",
              week_start: null,
              week_end: null,
            },
          ],
          200,
        );
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    renderPlanning();

    const cellButton = await screen.findByRole("button", {
      name: "Jean Dupont - 01/12/2026 - 07-19 - JT",
    });
    expect(
      screen.queryByRole("button", { name: "Alertes pour Jean Dupont" }),
    ).not.toBeInTheDocument();

    fireEvent.click(cellButton);
    const typeSelect = await screen.findByLabelText("Type d'horaire");
    fireEvent.change(typeSelect, { target: { value: "2" } });

    const saveButton = screen.getByRole("button", { name: "Enregistrer" });
    await waitFor(() => {
      expect(saveButton).not.toBeDisabled();
    });
    fireEvent.click(saveButton);

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    const agentIndicator = await screen.findByRole("button", {
      name: "Alertes pour Jean Dupont",
    });
    expect(agentIndicator).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Alertes du 01/12/2026 pour Jean Dupont" }),
    ).toBeInTheDocument();
    expect(deviationsCallUrl).toContain("user_id=1");
    expect(deviationsCallUrl).toContain("date_debut=2026-12-01");
    expect(deviationsCallUrl).toContain("date_fin=2026-12-03");
    expect(gridCallCount).toBe(1);
  });

  it("colore les jours fériés dans la frise et regroupe le département en label vertical (rowSpan)", async () => {
    const adminUser = makeUser({ role: "admin" });
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: adminUser,
    };

    const baseGrid = makeGrid({
      period_start: "2026-12-24",
      period_end: "2026-12-26",
      reference_date: "2026-12-25",
      holidays: [{ date: "2026-12-25", nom: "Noël" }],
      rows: [
        {
          ...makeGrid().rows[0],
          user_id: 1,
          nom: "Dupont",
          prenom: "Jean",
          departement_id: 1,
          departement_nom: "Centrale",
          assignments: [],
        },
        {
          ...makeGrid().rows[0],
          user_id: 2,
          matricule: "E1002",
          nom: "Martin",
          prenom: "Claire",
          departement_id: 1,
          departement_nom: "Centrale",
          assignments: [],
        },
      ],
    });

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (url.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta(), 200);
      }
      if (url.includes("/api/v1/planning/departement")) {
        return jsonResponse(baseGrid, 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
    });

    renderPlanning();

    const holidayHeader = await screen.findByText("Ven 25/12/26");
    expect(holidayHeader).toHaveAttribute("title", "Jour férié : Noël");
    expect(holidayHeader.className).toContain("bg-amber-100/80");

    const deptLabel = screen.getByText("Centrale");
    const deptTd = deptLabel.closest("td");
    expect(deptTd).toHaveAttribute("rowspan", "2");
    expect(deptTd).toHaveAttribute("title", "Centrale");
  });

  it("permet le fractionnement multi-créneaux via + puis affiche JTC et RC côte à côte", async () => {
    const adminUser = makeUser({ role: "admin" });
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: adminUser,
    };

    const meta = makeMeta();
    meta.shift_types = [
      {
        id: 1,
        code: "JTC",
        nom: "Jour Terrain Court",
        couleur: "#0ea5e9",
        utilisable_dans_roulement: true,
      },
      {
        id: 3,
        code: "RC",
        nom: "Repos Compensateur",
        couleur: "#22c55e",
        utilisable_dans_roulement: false,
      },
    ];

    const splitGrid = makeGrid({
      rows: [
        {
          ...makeGrid().rows[0],
          assignments: [
            {
              id: 201,
              date: "2026-12-01",
              demi_journee: "07-19",
              type_horaire_id: 1,
              type_horaire_code: "JTC",
              type_horaire_nom: "Jour Terrain Court",
              type_horaire_couleur: "#0ea5e9",
              heure_debut: "07:00",
              heure_fin: "19:00",
              statut: "planifie",
              is_manual: false,
              override_reason: null,
              poste_id: 1,
              equipe_id: 1,
            },
          ],
        },
      ],
    });

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (url.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(meta, 200);
      }
      if (url.includes("/api/v1/planning/departement")) {
        return jsonResponse(splitGrid, 200);
      }
      if (url.endsWith("/api/v1/assignments/check") && method === "POST") {
        return jsonResponse({ has_conflicts: false, conflicts: [] }, 200);
      }
      if (url.includes("/api/v1/planning/deviations") && method === "GET") {
        return jsonResponse([], 200);
      }
      if (url.endsWith("/api/v1/assignments") && method === "POST") {
        const parsedBody = init?.body ? JSON.parse(String(init.body)) : {};
        expect(parsedBody.replace_existing).toBe(false);
        const jtcTrimmed = {
          id: 201,
          date: "2026-12-01",
          demi_journee: "07-19" as const,
          type_horaire_id: 1,
          type_horaire_code: "JTC",
          type_horaire_nom: "Jour Terrain Court",
          type_horaire_couleur: "#0ea5e9",
          heure_debut: "07:00",
          heure_fin: "12:00",
          statut: "planifie" as const,
          is_manual: true,
          override_reason: null,
          poste_id: 1,
          equipe_id: 1,
        };
        const rcCreated = {
          id: 202,
          date: "2026-12-01",
          demi_journee: "07-19" as const,
          type_horaire_id: 3,
          type_horaire_code: "RC",
          type_horaire_nom: "Repos Compensateur",
          type_horaire_couleur: "#22c55e",
          heure_debut: "12:00",
          heure_fin: "19:00",
          statut: "planifie" as const,
          is_manual: true,
          override_reason: null,
          poste_id: 1,
          equipe_id: 1,
        };
        return jsonResponse(
          {
            ...rcCreated,
            user_id: 1,
            cell_assignments: [jtcTrimmed, rcCreated],
          },
          201,
        );
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    renderPlanning();

    const plusButton = await screen.findByRole("button", {
      name: "Ajouter un créneau pour Jean Dupont - 01/12/2026 - 07-19",
    });
    fireEvent.click(plusButton);

    const dialog = await screen.findByRole("dialog", { name: "Créer un créneau" });
    expect(within(dialog).queryByLabelText("Statut")).not.toBeInTheDocument();
    expect(within(dialog).getByLabelText("Heure début")).toHaveValue("12:00");
    expect(within(dialog).getByLabelText("Heure fin")).toHaveValue("19:00");
    expect(within(dialog).getByText(/Créneau\(x\) déjà présent\(s\)/i)).toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText("Type d'horaire"), {
      target: { value: "3" },
    });

    const saveButton = within(dialog).getByRole("button", { name: "Enregistrer" });
    await waitFor(() => {
      expect(saveButton).not.toBeDisabled();
    });
    fireEvent.click(saveButton);

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    expect(
      screen.getByRole("button", { name: "Jean Dupont - 01/12/2026 - 07-19 - JTC" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Jean Dupont - 01/12/2026 - 07-19 - RC" }),
    ).toBeInTheDocument();
  });
});

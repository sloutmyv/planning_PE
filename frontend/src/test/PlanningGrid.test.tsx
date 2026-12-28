import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import CalendarGrid from "../components/planning/CalendarGrid";
import {
  computeHalfDayGeometry,
  sliceAssignmentToHalfDaySegments,
} from "../components/planning/slotGeometry";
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

  it("modifie un créneau sans vérification de conflit (check_conflicts: false), met à jour multi-cellules via affected_assignments et n'appelle ni /assignments/check ni /planning/deviations", async () => {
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
    let gridUrl = "";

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
        gridUrl = url;
        return jsonResponse(makeGrid(), 200);
      }
      if (url.endsWith("/api/v1/assignments/101") && method === "PUT") {
        putBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        const seg1 = {
          id: 101,
          date: "2026-12-01",
          demi_journee: "07-19" as const,
          type_horaire_id: 2,
          type_horaire_code: "NUIT",
          type_horaire_nom: "Nuit",
          type_horaire_couleur: "#1e293b",
          heure_debut: "07:00",
          heure_fin: "19:00",
          duree_travail_minutes: 720,
          duree_pause_minutes: 0,
          statut: "planifie" as const,
          is_manual: true,
          override_reason: null,
          poste_id: 1,
          equipe_id: 1,
        };
        const seg2 = {
          id: 199,
          date: "2026-12-01",
          demi_journee: "19-07" as const,
          type_horaire_id: 2,
          type_horaire_code: "NUIT",
          type_horaire_nom: "Nuit",
          type_horaire_couleur: "#1e293b",
          heure_debut: "19:00",
          heure_fin: "21:00",
          duree_travail_minutes: 120,
          duree_pause_minutes: 0,
          statut: "planifie" as const,
          is_manual: true,
          override_reason: null,
          poste_id: 1,
          equipe_id: 1,
        };
        return jsonResponse(
          {
            ...seg1,
            user_id: 1,
            affected_assignments: [seg1, seg2],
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
    expect(gridUrl).toContain("include_deviations=false");

    fireEvent.click(cellButton);

    const dialog = await screen.findByRole("dialog", { name: "Modifier le créneau" });
    expect(within(dialog).getByLabelText("Date début")).toHaveValue("2026-12-01");
    expect(within(dialog).getByLabelText("Heure début")).toHaveValue("07:00");
    expect(within(dialog).getByLabelText("Date fin")).toHaveValue("2026-12-01");
    expect(within(dialog).getByLabelText("Heure fin")).toHaveValue("19:00");
    expect(within(dialog).queryByLabelText("Statut")).not.toBeInTheDocument();
    expect(within(dialog).queryByText(/Vérification des conflits/i)).not.toBeInTheDocument();
    expect(within(dialog).queryByLabelText(/Forcer l'affectation/i)).not.toBeInTheDocument();

    fireEvent.change(within(dialog).getByLabelText("Type d'horaire"), {
      target: { value: "2" },
    });
    fireEvent.change(within(dialog).getByLabelText("Heure fin"), {
      target: { value: "21:00" },
    });

    fireEvent.click(within(dialog).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    expect(putBody).toMatchObject({
      type_horaire_id: 2,
      date_debut: "2026-12-01",
      date_fin: "2026-12-01",
      heure_debut: "07:00",
      heure_fin: "21:00",
      check_conflicts: false,
    });

    expect(
      screen.getByRole("button", { name: "Jean Dupont - 01/12/2026 - 07-19 - NUIT" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Jean Dupont - 01/12/2026 - 19-07 - NUIT" }),
    ).toBeInTheDocument();
    expect(gridCallCount).toBe(1);

    const calledUrls = fetchMock.mock.calls.map(([input]) =>
      typeof input === "string" ? input : input.toString(),
    );
    expect(calledUrls.some((url) => url.includes("/api/v1/assignments/check"))).toBe(false);
    expect(calledUrls.some((url) => url.includes("/api/v1/planning/deviations"))).toBe(false);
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

  it("positionne les créneaux proportionnellement sur 720 min, masque le code trop large, affiche le tooltip sans statut et ne rend aucun DeviationIndicator", async () => {
    const adminUser = makeUser({ role: "admin" });
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: adminUser,
    };

    const proportionalGrid = makeGrid({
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
      rows: [
        {
          ...makeGrid().rows[0],
          assignments: [
            {
              id: 301,
              date: "2026-12-01",
              demi_journee: "07-19",
              type_horaire_id: 1,
              type_horaire_code: "JT",
              type_horaire_nom: "Jour Terrain",
              type_horaire_couleur: "#0ea5e9",
              heure_debut: "07:00",
              heure_fin: "12:00",
              duree_travail_minutes: 270,
              duree_pause_minutes: 30,
              statut: "planifie",
              is_manual: false,
              override_reason: null,
              poste_id: 1,
              equipe_id: 1,
            },
            {
              id: 302,
              date: "2026-12-01",
              demi_journee: "07-19",
              type_horaire_id: 2,
              type_horaire_code: "RC",
              type_horaire_nom: "Repos Compensateur",
              type_horaire_couleur: "#22c55e",
              heure_debut: "12:00",
              heure_fin: "19:00",
              duree_travail_minutes: 420,
              duree_pause_minutes: 0,
              statut: "planifie",
              is_manual: false,
              override_reason: null,
              poste_id: 1,
              equipe_id: 1,
            },
            {
              id: 303,
              date: "2026-12-01",
              demi_journee: "19-07",
              type_horaire_id: 2,
              type_horaire_code: "NUIT",
              type_horaire_nom: "Nuit Courte",
              type_horaire_couleur: "#1e293b",
              heure_debut: "19:00",
              heure_fin: "21:00",
              duree_travail_minutes: 120,
              duree_pause_minutes: 0,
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

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (url.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta(), 200);
      }
      if (url.includes("/api/v1/planning/departement")) {
        return jsonResponse(proportionalGrid, 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
    });

    renderPlanning();

    const jtButton = await screen.findByRole("button", {
      name: "Jean Dupont - 01/12/2026 - 07-19 - JT",
    });
    const rcButton = screen.getByRole("button", {
      name: "Jean Dupont - 01/12/2026 - 07-19 - RC",
    });
    const nuitShortButton = screen.getByRole("button", {
      name: "Jean Dupont - 01/12/2026 - 19-07 - NUIT",
    });

    expect(parseFloat(jtButton.style.left)).toBeCloseTo(0, 3);
    expect(parseFloat(jtButton.style.width)).toBeCloseTo((300 / 720) * 100, 3);
    expect(parseFloat(rcButton.style.left)).toBeCloseTo((300 / 720) * 100, 3);
    expect(parseFloat(rcButton.style.width)).toBeCloseTo((420 / 720) * 100, 3);
    expect(parseFloat(nuitShortButton.style.left)).toBeCloseTo(0, 3);
    expect(parseFloat(nuitShortButton.style.width)).toBeCloseTo((120 / 720) * 100, 3);

    // Code masqué automatiquement sur le créneau très court (NUIT = 4*6+4 = 28px > 7px)
    const nuitBadge = nuitShortButton.querySelector("span[data-label-hidden]");
    expect(nuitBadge).toHaveAttribute("data-label-hidden", "true");
    expect(nuitBadge?.textContent).toBe("");
    expect(nuitBadge).not.toHaveAttribute("title");

    // Survol case NUIT -> détail créneau + cumul 24h (11h30 + 2h = 13h30), sans demi-journée ni tag Sur mesure
    const nuitCell = nuitShortButton.closest("td");
    expect(nuitCell).not.toBeNull();
    expect(nuitCell).not.toHaveAttribute("title");
    fireEvent.mouseEnter(nuitCell!);
    const nuitTooltip = screen.getByRole("tooltip");
    expect(nuitTooltip.textContent).toContain("Mar 01/12/2026");
    expect(nuitTooltip.textContent).toContain("NUIT — Nuit Courte (19:00–21:00)");
    expect(nuitTooltip.textContent).toContain("2h");
    expect(nuitTooltip.textContent).toContain("Travail effectif 24h : 13h30");
    expect(nuitTooltip.textContent).not.toContain("Demi-journée");
    expect(nuitTooltip.textContent).not.toContain("07-19");
    expect(nuitTooltip.textContent).not.toContain("19-07");
    expect(nuitTooltip.textContent).not.toContain("Sur mesure");
    expect(nuitTooltip.textContent).not.toMatch(/planifi/i);

    // Survol case JT -> détail pause + cumul 24h (13h30), sans demi-journée ni tag Sur mesure
    const jtCell = jtButton.closest("td");
    expect(jtCell).not.toBeNull();
    fireEvent.mouseEnter(jtCell!);
    const jtTooltip = screen.getByRole("tooltip");
    expect(jtTooltip.textContent).toContain("Mar 01/12/2026");
    expect(jtTooltip.textContent).toContain("JT — Jour Terrain (07:00–12:00)");
    expect(jtTooltip.textContent).toContain("4h30 (pause 0h30)");
    expect(jtTooltip.textContent).toContain("Travail effectif 24h : 13h30");
    expect(jtTooltip.textContent).not.toContain("Demi-journée");
    expect(jtTooltip.textContent).not.toContain("07-19");
    expect(jtTooltip.textContent).not.toContain("19-07");
    expect(jtTooltip.textContent).not.toContain("Sur mesure");
    expect(jtTooltip.textContent).not.toMatch(/planifi/i);
    fireEvent.mouseLeave(jtCell!);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();

    // Aucun DeviationIndicator rendu
    expect(
      screen.queryByRole("button", { name: /Alertes pour/i }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /Alertes du/i }),
    ).not.toBeInTheDocument();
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
    expect(holidayHeader.className).toContain("bg-amber-200");
    expect(holidayHeader.className).not.toContain("bg-amber-200/85");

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
      if (url.endsWith("/api/v1/assignments") && method === "POST") {
        const parsedBody = init?.body ? JSON.parse(String(init.body)) : {};
        expect(parsedBody.replace_existing).toBe(false);
        expect(parsedBody.check_conflicts).toBe(false);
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

  it("n'affiche le rond jaune que pour un créneau sur mesure sans plan_journalier_id", async () => {
    const adminUser = makeUser({ role: "admin" });
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: adminUser,
    };

    const grid = makeGrid({
      period_start: "2026-12-01",
      period_end: "2026-12-02",
      reference_date: "2026-12-01",
      rows: [
        {
          ...makeGrid().rows[0],
          assignments: [
            {
              id: 301,
              date: "2026-12-01",
              demi_journee: "07-19",
              type_horaire_id: 1,
              type_horaire_code: "JTC",
              type_horaire_nom: "Jour Terrain Court",
              type_horaire_couleur: "#0ea5e9",
              heure_debut: "07:00",
              heure_fin: "19:00",
              duree_travail_minutes: 600,
              duree_pause_minutes: 120,
              plan_journalier_id: 10,
              statut: "planifie",
              is_manual: true,
              override_reason: null,
              poste_id: 1,
              equipe_id: 1,
            },
            {
              id: 302,
              date: "2026-12-02",
              demi_journee: "07-19",
              type_horaire_id: 1,
              type_horaire_code: "HS",
              type_horaire_nom: "Heures Sup",
              type_horaire_couleur: "#f97316",
              heure_debut: "07:00",
              heure_fin: "10:00",
              duree_travail_minutes: 180,
              duree_pause_minutes: 0,
              plan_journalier_id: null,
              statut: "planifie",
              is_manual: true,
              override_reason: null,
              poste_id: 1,
              equipe_id: 1,
            },
          ],
        },
      ],
    });

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) return jsonResponse(tokenPayload, 200);
      if (url.endsWith("/api/v1/planning/meta")) return jsonResponse(makeMeta(), 200);
      if (url.includes("/api/v1/planning/departement")) return jsonResponse(grid, 200);
      return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
    });

    renderPlanning();

    const jtcButton = await screen.findByRole("button", {
      name: "Jean Dupont - 01/12/2026 - 07-19 - JTC",
    });
    expect(within(jtcButton).queryByLabelText("Créneau sur mesure")).not.toBeInTheDocument();

    const hsButton = screen.getByRole("button", {
      name: "Jean Dupont - 02/12/2026 - 07-19 - HS",
    });
    expect(within(hsButton).getByLabelText("Créneau sur mesure")).toBeInTheDocument();
  });

  it("pré-sélectionne le mode Roulement journalier et envoie plan_journalier_id dans AssignmentEditModal", async () => {
    const adminUser = makeUser({ role: "admin" });
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: adminUser,
    };

    const meta = makeMeta();
    meta.plans_journalier = [
      {
        id: 10,
        nom: "PE01",
        service_id: 1,
        type_horaire_id: 1,
        type_horaire_code: "JTC",
        type_horaire_nom: "Jour Terrain Court",
        type_horaire_couleur: "#0ea5e9",
        heure_debut: "07:00",
        heure_fin: "19:00",
        pause_debut: "11:00",
        pause_fin: "13:00",
        duree_travail_minutes: 600,
        duree_pause_minutes: 120,
      },
    ];

    const grid = makeGrid({
      period_start: "2026-12-01",
      period_end: "2026-12-01",
      reference_date: "2026-12-01",
      rows: [
        {
          ...makeGrid().rows[0],
          assignments: [
            {
              id: 401,
              date: "2026-12-01",
              demi_journee: "07-19",
              type_horaire_id: 1,
              type_horaire_code: "JTC",
              type_horaire_nom: "Jour Terrain Court",
              type_horaire_couleur: "#0ea5e9",
              heure_debut: "07:00",
              heure_fin: "19:00",
              duree_travail_minutes: 600,
              duree_pause_minutes: 120,
              plan_journalier_id: 10,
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

    let putBody: Record<string, unknown> | null = null;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      if (url.endsWith("/api/v1/auth/refresh")) return jsonResponse(tokenPayload, 200);
      if (url.endsWith("/api/v1/planning/meta")) return jsonResponse(meta, 200);
      if (url.includes("/api/v1/planning/departement")) return jsonResponse(grid, 200);
      if (url.endsWith("/api/v1/assignments/401") && method === "PUT") {
        putBody = init?.body ? JSON.parse(String(init.body)) : {};
        return jsonResponse({ ...grid.rows[0].assignments[0], user_id: 1 }, 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    renderPlanning();

    fireEvent.click(
      await screen.findByRole("button", { name: "Jean Dupont - 01/12/2026 - 07-19 - JTC" }),
    );

    const dialog = await screen.findByRole("dialog", { name: "Modifier le créneau" });
    expect(within(dialog).getByRole("tab", { name: "Roulement journalier" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(within(dialog).getByLabelText("Roulement journalier")).toHaveValue("10");

    fireEvent.click(within(dialog).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => {
      expect(putBody).not.toBeNull();
    });
    expect(putBody).toMatchObject({ plan_journalier_id: 10 });
  });

  it("affiche le temps de travail effectif (JTC 10h + HS 2h = 12h, CP repos = 0h) dans les tooltips", async () => {
    const adminUser = makeUser({ role: "admin" });
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: adminUser,
    };

    const grid = makeGrid({
      period_start: "2026-12-01",
      period_end: "2026-12-02",
      reference_date: "2026-12-01",
      rows: [
        {
          ...makeGrid().rows[0],
          assignments: [
            {
              id: 501,
              date: "2026-12-01",
              demi_journee: "07-19",
              type_horaire_id: 1,
              type_horaire_code: "JTC",
              type_horaire_nom: "Jour Terrain Court",
              type_horaire_couleur: "#0ea5e9",
              heure_debut: "07:00",
              heure_fin: "19:00",
              duree_travail_minutes: 600,
              duree_pause_minutes: 120,
              plan_journalier_id: 10,
              statut: "planifie",
              is_manual: false,
              override_reason: null,
              poste_id: 1,
              equipe_id: 1,
            },
            {
              id: 502,
              date: "2026-12-01",
              demi_journee: "07-19",
              type_horaire_id: 2,
              type_horaire_code: "HS",
              type_horaire_nom: "Heures Sup",
              type_horaire_couleur: "#f97316",
              heure_debut: "11:00",
              heure_fin: "13:00",
              duree_travail_minutes: 120,
              duree_pause_minutes: 0,
              plan_journalier_id: null,
              statut: "planifie",
              is_manual: true,
              override_reason: null,
              poste_id: 1,
              equipe_id: 1,
            },
            {
              id: 503,
              date: "2026-12-02",
              demi_journee: "07-19",
              type_horaire_id: 3,
              type_horaire_code: "CP",
              type_horaire_nom: "Congé payé",
              type_horaire_couleur: "#22c55e",
              heure_debut: "07:00",
              heure_fin: "19:00",
              duree_travail_minutes: 720,
              duree_pause_minutes: 0,
              est_heure_repos: true,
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

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) return jsonResponse(tokenPayload, 200);
      if (url.endsWith("/api/v1/planning/meta")) return jsonResponse(makeMeta(), 200);
      if (url.includes("/api/v1/planning/departement")) return jsonResponse(grid, 200);
      return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
    });

    renderPlanning();

    const jtcButton = await screen.findByRole("button", {
      name: "Jean Dupont - 01/12/2026 - 07-19 - JTC",
    });
    const jtcCell = jtcButton.closest("td");
    expect(jtcCell).not.toBeNull();
    expect(jtcCell).not.toHaveAttribute("title");
    fireEvent.mouseEnter(jtcCell!);
    const jtcTooltip = screen.getByRole("tooltip");
    expect(jtcTooltip.textContent).toContain("Travail effectif 24h : 12h");
    expect(jtcTooltip.textContent).not.toContain("Demi-journée");
    expect(jtcTooltip.textContent).not.toContain("dont");
    expect(jtcTooltip.textContent).not.toContain("Sur mesure");

    // Survol de la case vide 19-07 du 01/12/2026 -> affiche quand même le total 24h sans demi-journée ni HS
    const emptyNightBtn = screen.getByRole("button", {
      name: "Jean Dupont - 01/12/2026 - 19-07 - Vide",
    });
    const emptyNightCell = emptyNightBtn.closest("td");
    expect(emptyNightCell).not.toBeNull();
    fireEvent.mouseEnter(emptyNightCell!);
    const emptyTooltip = screen.getByRole("tooltip");
    expect(emptyTooltip.textContent).toContain("Aucun créneau");
    expect(emptyTooltip.textContent).not.toContain("demi-journée");
    expect(emptyTooltip.textContent).toContain("Travail effectif 24h : 12h");
    expect(emptyTooltip.textContent).not.toContain("dont");

    const cpButton = screen.getByRole("button", {
      name: "Jean Dupont - 02/12/2026 - 07-19 - CP",
    });
    const cpCell = cpButton.closest("td");
    expect(cpCell).not.toBeNull();
    fireEvent.mouseEnter(cpCell!);
    const cpTooltip = screen.getByRole("tooltip");
    expect(cpTooltip.textContent).toContain("Repos (0h)");
    expect(cpTooltip.textContent).toContain("Travail effectif 24h : 0h");

    fireEvent.mouseLeave(cpCell!);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("fusionne un créneau sur mesure multi-jours (custom_group_id) en un seul <td colSpan> et affiche 2 lignes Poste Vacant distinctes", async () => {
    const adminUser = makeUser({ role: "admin" });
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: adminUser,
    };

    const grid = makeGrid({
      period_start: "2026-12-01",
      period_end: "2026-12-02",
      reference_date: "2026-12-01",
      rows: [
        {
          ...makeGrid().rows[0],
          user_id: 99,
          matricule: "VACANT",
          nom: "Vacant",
          prenom: "Poste",
          poste_id: 1,
          poste_nom: "Opérateur 1",
          is_vacant_placeholder: true,
          assignments: [
            {
              id: 601,
              date: "2026-12-01",
              demi_journee: "07-19",
              type_horaire_id: 1,
              type_horaire_code: "STG",
              type_horaire_nom: "Stage",
              type_horaire_couleur: "#8b5cf6",
              heure_debut: "07:00",
              heure_fin: "19:00",
              duree_travail_minutes: 600,
              duree_pause_minutes: 120,
              custom_group_id: "grp-123",
              plan_journalier_id: null,
              statut: "planifie",
              is_manual: true,
              override_reason: null,
              poste_id: 1,
              equipe_id: 1,
            },
            {
              id: 602,
              date: "2026-12-01",
              demi_journee: "19-07",
              type_horaire_id: 1,
              type_horaire_code: "STG",
              type_horaire_nom: "Stage",
              type_horaire_couleur: "#8b5cf6",
              heure_debut: "19:00",
              heure_fin: "07:00",
              duree_travail_minutes: 720,
              duree_pause_minutes: 0,
              custom_group_id: "grp-123",
              plan_journalier_id: null,
              statut: "planifie",
              is_manual: true,
              override_reason: null,
              poste_id: 1,
              equipe_id: 1,
            },
          ],
        },
        {
          ...makeGrid().rows[0],
          user_id: 99,
          matricule: "VACANT",
          nom: "Vacant",
          prenom: "Poste",
          poste_id: 2,
          poste_nom: "Opérateur 2",
          is_vacant_placeholder: true,
          assignments: [],
        },
      ],
    });

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) return jsonResponse(tokenPayload, 200);
      if (url.endsWith("/api/v1/planning/meta")) return jsonResponse(makeMeta(), 200);
      if (url.includes("/api/v1/planning/departement")) return jsonResponse(grid, 200);
      return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
    });

    renderPlanning();

    const vacantBadges = await screen.findAllByText("Poste Vacant");
    expect(vacantBadges).toHaveLength(2);
    expect(screen.getByText("Opérateur 1")).toBeInTheDocument();
    expect(screen.getByText("Opérateur 2")).toBeInTheDocument();

    const mergedTd = document.querySelector('td[data-merged-span="2"]');
    expect(mergedTd).not.toBeNull();
    expect(mergedTd).toHaveAttribute("colspan", "2");
    expect(mergedTd).not.toHaveAttribute("title");

    fireEvent.mouseEnter(mergedTd!);
    const mergedTooltip = screen.getByRole("tooltip");
    expect(mergedTooltip.textContent).toContain("Travail effectif période : 22h (pause 2h)");
    expect(mergedTooltip.textContent).toContain("Travail effectif 24h : 22h");
    expect(mergedTooltip.textContent).not.toContain("Sur mesure");
    fireEvent.mouseLeave(mergedTd!);
    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  });

  it("supprime la tranche fantôme sur le 2e jour après raccourcissement d'un créneau HS groupé multi-jours", async () => {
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
        id: 2,
        code: "HS",
        nom: "Heures supplémentaires",
        couleur: "#f97316",
        utilisable_dans_roulement: false,
      },
    ];

    const grid = makeGrid({
      period_start: "2026-12-21",
      period_end: "2026-12-22",
      reference_date: "2026-12-21",
      rows: [
        {
          ...makeGrid().rows[0],
          assignments: [
            {
              id: 194,
              date: "2026-12-21",
              demi_journee: "19-07",
              type_horaire_id: 2,
              type_horaire_code: "HS",
              type_horaire_nom: "Heures supplémentaires",
              type_horaire_couleur: "#f97316",
              heure_debut: "19:00",
              heure_fin: "07:00",
              duree_travail_minutes: 720,
              duree_pause_minutes: 0,
              custom_group_id: "grp-hs-2d",
              plan_journalier_id: null,
              statut: "planifie",
              is_manual: true,
              override_reason: null,
              poste_id: 1,
              equipe_id: 1,
            },
            {
              id: 195,
              date: "2026-12-22",
              demi_journee: "07-19",
              type_horaire_id: 2,
              type_horaire_code: "HS",
              type_horaire_nom: "Heures supplémentaires",
              type_horaire_couleur: "#f97316",
              heure_debut: "07:00",
              heure_fin: "12:00",
              duree_travail_minutes: 300,
              duree_pause_minutes: 0,
              custom_group_id: "grp-hs-2d",
              plan_journalier_id: null,
              statut: "planifie",
              is_manual: true,
              override_reason: null,
              poste_id: 1,
              equipe_id: 1,
            },
          ],
        },
      ],
    });

    const hs194Updated = {
      id: 194,
      user_id: 1,
      user_matricule: "E1001",
      user_nom: "Dupont",
      user_prenom: "Jean",
      date: "2026-12-21",
      demi_journee: "19-07" as const,
      type_horaire_id: 2,
      type_horaire_code: "HS",
      type_horaire_nom: "Heures supplémentaires",
      type_horaire_couleur: "#f97316",
      heure_debut: "19:00",
      heure_fin: "22:00",
      duree_travail_minutes: 180,
      duree_pause_minutes: 0,
      custom_group_id: null,
      plan_journalier_id: null,
      statut: "planifie" as const,
      is_manual: true,
      override_reason: null,
      poste_id: 1,
      equipe_id: 1,
      created_at: "2026-12-21T00:00:00Z",
      updated_at: "2026-12-21T00:00:00Z",
    };

    const putPayloads: Record<string, unknown>[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      if (url.endsWith("/api/v1/auth/refresh")) return jsonResponse(tokenPayload, 200);
      if (url.endsWith("/api/v1/planning/meta")) return jsonResponse(meta, 200);
      if (url.includes("/api/v1/planning/departement")) return jsonResponse(grid, 200);
      if (url.endsWith("/api/v1/assignments/194") && method === "PUT") {
        putPayloads.push(init?.body ? JSON.parse(String(init.body)) : {});
        return jsonResponse(
          {
            ...hs194Updated,
            cell_assignments: [hs194Updated],
            affected_assignments: [hs194Updated],
          },
          200,
        );
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    renderPlanning();

    const mergedButton = await screen.findByRole("button", {
      name: "Jean Dupont - 21/12/2026 - 19-07 - HS (2 demi-journées)",
    });
    expect(document.querySelector('td[data-merged-span="2"]')).not.toBeNull();

    fireEvent.click(mergedButton);
    const dialog = await screen.findByRole("dialog");
    const dateFinInput = within(dialog).getByLabelText("Date fin");
    const heureFinInput = within(dialog).getByLabelText("Heure fin");
    fireEvent.change(dateFinInput, { target: { value: "2026-12-21" } });
    fireEvent.change(heureFinInput, { target: { value: "22:00" } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    expect(putPayloads).toHaveLength(1);
    expect(putPayloads[0].apply_to_group).toBe(true);
    expect(document.querySelector("td[data-merged-span]")).toBeNull();
    expect(
      screen.getByRole("button", { name: "Jean Dupont - 21/12/2026 - 19-07 - HS" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Jean Dupont - 22/12/2026 - 07-19 - Vide" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /22\/12\/2026 - 07-19 - HS/ }),
    ).not.toBeInTheDocument();
  });

  it("trie les types d'horaire par code, retire les phrases d'aide et affiche la description libre dans l'infobulle", async () => {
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
        code: "RC",
        nom: "Repos compensateur",
        couleur: "#22c55e",
        utilisable_dans_roulement: false,
      },
      {
        id: 2,
        code: "CP",
        nom: "Congés payés",
        couleur: "#10b981",
        utilisable_dans_roulement: false,
      },
      {
        id: 3,
        code: "FE",
        nom: "Formation extérieur",
        couleur: "#8b5cf6",
        utilisable_dans_roulement: false,
      },
    ];

    const grid = makeGrid({
      period_start: "2026-12-01",
      period_end: "2026-12-01",
      reference_date: "2026-12-01",
      rows: [
        {
          ...makeGrid().rows[0],
          assignments: [
            {
              id: 701,
              date: "2026-12-01",
              demi_journee: "07-19",
              type_horaire_id: 1,
              type_horaire_code: "RC",
              type_horaire_nom: "Repos compensateur",
              type_horaire_couleur: "#22c55e",
              heure_debut: "07:00",
              heure_fin: "12:00",
              duree_travail_minutes: 0,
              duree_pause_minutes: 0,
              est_heure_repos: true,
              statut: "planifie",
              is_manual: true,
              override_reason: null,
              poste_id: 1,
              equipe_id: 1,
            },
          ],
        },
      ],
    });

    const postPayloads: Record<string, unknown>[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      if (url.endsWith("/api/v1/auth/refresh")) return jsonResponse(tokenPayload, 200);
      if (url.endsWith("/api/v1/planning/meta")) return jsonResponse(meta, 200);
      if (url.includes("/api/v1/planning/departement")) return jsonResponse(grid, 200);
      if (url.endsWith("/api/v1/assignments") && method === "POST") {
        postPayloads.push(init?.body ? JSON.parse(String(init.body)) : {});
        const created = {
          id: 702,
          user_id: 1,
          user_matricule: "E1001",
          user_nom: "Dupont",
          user_prenom: "Jean",
          date: "2026-12-01",
          demi_journee: "07-19" as const,
          type_horaire_id: 3,
          type_horaire_code: "FE",
          type_horaire_nom: "Formation extérieur",
          type_horaire_couleur: "#8b5cf6",
          heure_debut: "12:00",
          heure_fin: "19:00",
          duree_travail_minutes: 420,
          duree_pause_minutes: 0,
          description: "Formation incendie bâtiment B",
          statut: "planifie" as const,
          is_manual: true,
          override_reason: null,
          poste_id: 1,
          equipe_id: 1,
          created_at: "2026-12-01T00:00:00Z",
          updated_at: "2026-12-01T00:00:00Z",
        };
        const existing = grid.rows[0].assignments[0];
        return jsonResponse(
          {
            ...created,
            cell_assignments: [existing, created],
            affected_assignments: [existing, created],
          },
          201,
        );
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    renderPlanning();

    const addBtn = await screen.findByRole("button", {
      name: "Ajouter un créneau pour Jean Dupont - 01/12/2026 - 07-19",
    });
    fireEvent.click(addBtn);

    const dialog = await screen.findByRole("dialog", { name: "Créer un créneau" });

    // Phrases d'aide retirées
    expect(
      within(dialog).queryByText(/Un créneau dépassant 07:00/i),
    ).not.toBeInTheDocument();
    expect(
      within(dialog).queryByText(/automatiquement ajusté si nécessaire/i),
    ).not.toBeInTheDocument();

    // Tri alphabétique strict par code
    const typeSelect = within(dialog).getByLabelText("Type d'horaire") as HTMLSelectElement;
    const optionLabels = Array.from(typeSelect.options)
      .slice(1)
      .map((opt) => opt.textContent);
    expect(optionLabels).toEqual([
      "CP — Congés payés",
      "FE — Formation extérieur",
      "RC — Repos compensateur",
    ]);

    fireEvent.change(typeSelect, { target: { value: "3" } });
    fireEvent.change(within(dialog).getByLabelText("Description"), {
      target: { value: "Formation incendie bâtiment B" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    expect(postPayloads).toHaveLength(1);
    expect(postPayloads[0].description).toBe("Formation incendie bâtiment B");

    const feButton = screen.getByRole("button", {
      name: "Jean Dupont - 01/12/2026 - 07-19 - FE",
    });
    const feCell = feButton.closest("td");
    expect(feCell).not.toBeNull();
    fireEvent.mouseEnter(feCell!);
    const tooltip = screen.getByRole("tooltip");
    expect(tooltip.textContent).toContain("Formation incendie bâtiment B");
  });

  it("ouvre le menu Export PDF et télécharge le planning en PDF", async () => {
    const adminUser = makeUser({ role: "admin" });
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: adminUser,
    };

    const originalCreateObjectURL = URL.createObjectURL;
    const originalRevokeObjectURL = URL.revokeObjectURL;
    const createObjectURLMock = vi.fn(() => "blob:mock-pdf");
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

    try {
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
        if (url.includes("/api/v1/export/pdf")) {
          return new Response(new Blob(["%PDF-1.4"], { type: "application/pdf" }), {
            status: 200,
            headers: {
              "Content-Type": "application/pdf",
              "Content-Disposition": 'attachment; filename="planning_test.pdf"',
            },
          });
        }
        return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
      });

      renderPlanning();

      const exportTrigger = await screen.findByRole("button", { name: /Export PDF/i });
      await screen.findByText("Mar 01/12/26");

      fireEvent.click(exportTrigger);
      const planningItem = await screen.findByRole("menuitem", { name: "Planning (PDF)" });
      fireEvent.click(planningItem);

      await waitFor(() => {
        const calledUrls = fetchMock.mock.calls.map(([input]) =>
          typeof input === "string" ? input : input.toString(),
        );
        expect(
          calledUrls.some(
            (url) => url.includes("/api/v1/export/pdf") && url.includes("type=planning"),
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

  it("affiche le mois calendaire complet, remet scrollLeft à 0 hors jour J et centre le jour J quand il est visible", () => {
    const clientWidthSpy = vi
      .spyOn(HTMLElement.prototype, "clientWidth", "get")
      .mockReturnValue(800);
    const offsetLeftSpy = vi
      .spyOn(HTMLElement.prototype, "offsetLeft", "get")
      .mockImplementation(function (this: HTMLElement) {
        if (this.tagName === "TH" && this.textContent === "Lun 26/01/26") {
          return 1200;
        }
        return 0;
      });
    const offsetWidthSpy = vi
      .spyOn(HTMLElement.prototype, "offsetWidth", "get")
      .mockImplementation(function (this: HTMLElement) {
        if (this.tagName === "TH" && this.textContent === "Lun 26/01/26") {
          return 88;
        }
        return 0;
      });

    vi.useFakeTimers({ toFake: ["Date"] });
    try {
      // 1. Jour J hors janvier 2026 (ex. 26/12/2026) -> les 31 jours sont affichés et scrollLeft = 0
      vi.setSystemTime(new Date(2026, 11, 26, 10, 0, 0));
      const januaryGrid = makeGrid({
        period: "1m",
        reference_date: "2026-01-15",
        period_start: "2026-01-01",
        period_end: "2026-01-31",
      });

      const { container, rerender, unmount } = render(<CalendarGrid grid={januaryGrid} />);
      const scrollContainer = container.firstElementChild as HTMLDivElement;
      scrollContainer.scrollLeft = 450;

      expect(screen.getByText("Jeu 01/01/26")).toBeInTheDocument();
      expect(screen.getByText("Sam 31/01/26")).toBeInTheDocument();
      expect(screen.getAllByTitle("07-19")).toHaveLength(31);

      // Force le déclenchement de l'effet via reference_date lorsque le jour J n'est pas visible
      rerender(<CalendarGrid grid={{ ...januaryGrid, reference_date: "2026-01-26" }} />);
      expect(scrollContainer.scrollLeft).toBe(0);
      unmount();

      // 2. Jour J dans janvier 2026 (26/01/2026) -> scrollLeft centré sur la colonne du jour J
      vi.setSystemTime(new Date(2026, 0, 26, 10, 0, 0));
      const todayView = render(
        <CalendarGrid
          grid={{
            ...januaryGrid,
            reference_date: "2026-01-26",
          }}
        />,
      );
      const todayScrollContainer = todayView.container.firstElementChild as HTMLDivElement;
      // 1200 - 362 - (800 - 362 - 88) / 2 = 838 - 175 = 663
      expect(todayScrollContainer.scrollLeft).toBe(663);
    } finally {
      vi.useRealTimers();
      clientWidthSpy.mockRestore();
      offsetLeftSpy.mockRestore();
      offsetWidthSpy.mockRestore();
    }
  });

  it("applique rounded-sm, la limite entre équipes, les bordures J/N harmonisées et les tons distincts week-end / férié / jour J", () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 11, 2, 10, 0, 0)); // Mer 02/12/2026 = Jour J

    try {
      const grid = makeGrid({
        period: "1w",
        reference_date: "2026-12-02",
        period_start: "2026-12-01",
        period_end: "2026-12-06", // Mar(ouvré), Mer(Jour J), Jeu(férié), Ven(ouvré), Sam(WE), Dim(WE)
        holidays: [{ date: "2026-12-03", nom: "Fête locale" }],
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
                id: 201,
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
            ],
          },
          {
            user_id: 2,
            matricule: "E1002",
            nom: "Martin",
            prenom: "Claire",
            departement_id: 1,
            departement_nom: "Centrale",
            equipe_id: 1,
            equipe_nom: "Équipe A",
            equipe_couleur: "#2563eb",
            poste_id: 2,
            poste_nom: "Rondier",
            poste_ordre: 2,
            can_edit: true,
            n_chambre: null,
            arret_navette: null,
            assignments: [],
          },
          {
            user_id: 3,
            matricule: "E1003",
            nom: "Durand",
            prenom: "Paul",
            departement_id: 1,
            departement_nom: "Centrale",
            equipe_id: 2,
            equipe_nom: "Équipe B",
            equipe_couleur: "#16a34a",
            poste_id: 1,
            poste_nom: "Chef de quart",
            poste_ordre: 1,
            can_edit: true,
            n_chambre: null,
            arret_navette: null,
            assignments: [],
          },
        ],
      });

      const { container } = render(<CalendarGrid grid={grid} />);

      // 1. ShiftBadge : rounded-sm (et non rounded seule)
      const jtBadge = screen.getByText("JT").closest("span[style]")!;
      expect(jtBadge.className.split(/\s+/)).toContain("rounded-sm");
      expect(jtBadge.className.split(/\s+/)).not.toContain("rounded");

      // 2. Limite entre équipes uniquement sur la dernière ligne de l'équipe A
      const bodyRows = container.querySelectorAll("tbody tr");
      expect(bodyRows).toHaveLength(3);
      expect(bodyRows[0]).not.toHaveAttribute("data-team-boundary");
      expect(bodyRows[1]).toHaveAttribute("data-team-boundary", "true");
      expect(bodyRows[2]).not.toHaveAttribute("data-team-boundary");

      const row0Cells = bodyRows[0].querySelectorAll("td");
      // row0 a Département(0), Équipe(1), Poste(2), Agent(3), Mar J(4), Mar N(5), ...
      expect(row0Cells[4].className).toContain("border-b-slate-200");
      expect(row0Cells[5].className).toContain("border-b-slate-200");
      expect(row0Cells[4].className).not.toContain("border-slate-100");
      expect(row0Cells[5].className).not.toContain("border-slate-100");

      const row1Cells = bodyRows[1].querySelectorAll("td");
      expect(row1Cells[0].className).toContain("border-b-2");
      expect(row1Cells[0].className).toContain("border-b-slate-300");
      expect(row1Cells[3].className).toContain("border-b-2");
      expect(row1Cells[3].className).toContain("border-b-slate-300");

      // 3. Tons distincts Jour J (teal), Jour férié (amber), Week-end (slate-200)
      expect(screen.getByText("Mer 02/12/26").className).toContain("bg-teal-600");
      expect(screen.getByText("Jeu 03/12/26").className).toContain("bg-amber-200");
      expect(screen.getByText("Jeu 03/12/26").className).not.toContain("bg-amber-200/85");
      expect(screen.getByText("Sam 05/12/26").className).toContain("bg-slate-200");
      expect(screen.getByText("Sam 05/12/26").className).not.toContain("bg-slate-200/80");

      // Cellules corps sur row0 : Mar J(4), Mar N(5), Mer J(6), Mer N(7), Jeu J(8), Jeu N(9), Ven J(10), Ven N(11), Sam J(12)
      expect(row0Cells[6].className).toContain("bg-teal-100/55");
      expect(row0Cells[8].className).toContain("bg-amber-100/75");
      expect(row0Cells[12].className).toContain("bg-slate-200/50");
    } finally {
      vi.useRealTimers();
    }
  });

  it("calcule correctement la géométrie des créneaux de nuit débordant avant 19h ou après 7h et des demi-journées partielles", () => {
    // Créneaux de nuit du plan 4/3 LU-JE AM MOP débordant avant 19:00 / après 07:00
    expect(computeHalfDayGeometry("19-07", "18:45:00", "07:00:00")).toEqual({
      leftPercent: 0,
      widthPercent: 100,
      durationMinutes: 720,
      startOffsetMin: 0,
      endOffsetMin: 720,
    });
    expect(computeHalfDayGeometry("19-07", "18:15:00", "07:00:00")).toEqual({
      leftPercent: 0,
      widthPercent: 100,
      durationMinutes: 720,
      startOffsetMin: 0,
      endOffsetMin: 720,
    });
    expect(computeHalfDayGeometry("19-07", "16:15:00", "07:45:00")).toEqual({
      leftPercent: 0,
      widthPercent: 100,
      durationMinutes: 720,
      startOffsetMin: 0,
      endOffsetMin: 720,
    });
    expect(computeHalfDayGeometry("19-07", "19:00:00", "07:00:00")).toEqual({
      leftPercent: 0,
      widthPercent: 100,
      durationMinutes: 720,
      startOffsetMin: 0,
      endOffsetMin: 720,
    });

    // Nuits partielles soir / minuit / après minuit
    const evening = computeHalfDayGeometry("19-07", "19:00", "23:00");
    expect(evening.leftPercent).toBeCloseTo(0, 5);
    expect(evening.widthPercent).toBeCloseTo((240 / 720) * 100, 5);
    expect(evening.durationMinutes).toBe(240);

    const untilMidnight = computeHalfDayGeometry("19-07", "19:00", "00:00");
    expect(untilMidnight.leftPercent).toBeCloseTo(0, 5);
    expect(untilMidnight.widthPercent).toBeCloseTo((300 / 720) * 100, 5);
    expect(untilMidnight.durationMinutes).toBe(300);

    const afterMidnight = computeHalfDayGeometry("19-07", "00:00", "07:00");
    expect(afterMidnight.leftPercent).toBeCloseTo((300 / 720) * 100, 5);
    expect(afterMidnight.widthPercent).toBeCloseTo((420 / 720) * 100, 5);
    expect(afterMidnight.durationMinutes).toBe(420);

    const crossMidnight = computeHalfDayGeometry("19-07", "22:00", "02:00");
    expect(crossMidnight.leftPercent).toBeCloseTo((180 / 720) * 100, 5);
    expect(crossMidnight.widthPercent).toBeCloseTo((240 / 720) * 100, 5);
    expect(crossMidnight.durationMinutes).toBe(240);

    const lateNight = computeHalfDayGeometry("19-07", "02:00", "05:00");
    expect(lateNight.leftPercent).toBeCloseTo((420 / 720) * 100, 5);
    expect(lateNight.widthPercent).toBeCloseTo((180 / 720) * 100, 5);
    expect(lateNight.durationMinutes).toBe(180);

    // Créneaux de jour partiels (JT01 / JT03)
    const jt01 = computeHalfDayGeometry("07-19", "07:45:00", "18:45:00");
    expect(jt01.leftPercent).toBeCloseTo((45 / 720) * 100, 5);
    expect(jt01.widthPercent).toBeCloseTo((660 / 720) * 100, 5);
    expect(jt01.durationMinutes).toBe(660);

    const jt03 = computeHalfDayGeometry("07-19", "07:00:00", "16:15:00");
    expect(jt03.leftPercent).toBeCloseTo(0, 5);
    expect(jt03.widthPercent).toBeCloseTo((555 / 720) * 100, 5);
    expect(jt03.durationMinutes).toBe(555);

    // Cas dégénéré sans intersection -> repli plein cadre (jamais à left: 100%)
    expect(computeHalfDayGeometry("19-07", "08:00", "12:00")).toEqual({
      leftPercent: 0,
      widthPercent: 100,
      durationMinutes: 720,
      startOffsetMin: 0,
      endOffsetMin: 720,
    });
  });

  it("projette les créneaux débordants sur chaque demi-journée à leur heure réelle (sliceAssignmentToHalfDaySegments)", () => {
    const adSegments = sliceAssignmentToHalfDaySegments({
      date: "2026-01-23",
      demi_journee: "19-07",
      heure_debut: "16:15:00",
      heure_fin: "07:45:00",
    });
    expect(adSegments).toHaveLength(3);
    expect(adSegments[0]).toMatchObject({
      date: "2026-01-23",
      demiJournee: "07-19",
      heureDebut: "16:15",
      heureFin: "19:00",
      durationMinutes: 165,
      isSpillover: true,
    });
    expect(adSegments[0].leftPercent).toBeCloseTo((555 / 720) * 100, 3);
    expect(adSegments[0].widthPercent).toBeCloseTo((165 / 720) * 100, 3);

    expect(adSegments[1]).toMatchObject({
      date: "2026-01-23",
      demiJournee: "19-07",
      heureDebut: "19:00",
      heureFin: "07:00",
      leftPercent: 0,
      widthPercent: 100,
      durationMinutes: 720,
      isSpillover: false,
    });

    expect(adSegments[2]).toMatchObject({
      date: "2026-01-24",
      demiJournee: "07-19",
      heureDebut: "07:00",
      heureFin: "07:45",
      leftPercent: 0,
      widthPercent: 6.25,
      durationMinutes: 45,
      isSpillover: true,
    });

    const asSegments = sliceAssignmentToHalfDaySegments({
      date: "2026-01-05",
      demi_journee: "19-07",
      heure_debut: "18:45:00",
      heure_fin: "07:00:00",
    });
    expect(asSegments).toHaveLength(2);
    expect(asSegments[0]).toMatchObject({
      date: "2026-01-05",
      demiJournee: "07-19",
      heureDebut: "18:45",
      heureFin: "19:00",
      isSpillover: true,
    });
    expect(asSegments[1]).toMatchObject({
      date: "2026-01-05",
      demiJournee: "19-07",
      heureDebut: "19:00",
      heureFin: "07:00",
      isSpillover: false,
    });

    const jt01Segments = sliceAssignmentToHalfDaySegments({
      date: "2026-01-05",
      demi_journee: "07-19",
      heure_debut: "07:45:00",
      heure_fin: "18:45:00",
    });
    expect(jt01Segments).toHaveLength(1);
    expect(jt01Segments[0].isSpillover).toBe(false);

    const ntc01Segments = sliceAssignmentToHalfDaySegments({
      date: "2026-01-05",
      demi_journee: "19-07",
      heure_debut: "19:00:00",
      heure_fin: "07:00:00",
    });
    expect(ntc01Segments).toHaveLength(1);
    expect(ntc01Segments[0].isSpillover).toBe(false);
  });

  it("affiche les débordements AS/AD aux bonnes heures (clic éditant l'origine) et garde le libellé département visible et tronqué dans le flux", () => {
    const longDeptName =
      "Département Maintenance Opérationnelle et Conduite Très Longue Désignation";
    const grid = makeGrid({
      period: "1w",
      reference_date: "2026-01-05",
      period_start: "2026-01-05",
      period_end: "2026-01-07",
      rows: [
        {
          user_id: 9,
          matricule: "E1009",
          nom: "Durand",
          prenom: "Marc",
          departement_id: 1,
          departement_nom: longDeptName,
          equipe_id: 1,
          equipe_nom: "AM MOP",
          equipe_couleur: "#2563eb",
          poste_id: 1,
          poste_nom: "Tech",
          poste_ordre: 1,
          can_edit: true,
          n_chambre: null,
          arret_navette: null,
          assignments: [
            {
              id: 301,
              date: "2026-01-05",
              demi_journee: "19-07",
              type_horaire_id: 10,
              type_horaire_code: "AS",
              type_horaire_nom: "Astreinte Semaine",
              type_horaire_couleur: "#7c3aed",
              heure_debut: "18:45:00",
              heure_fin: "07:00:00",
              statut: "planifie",
              is_manual: false,
              override_reason: null,
              poste_id: 1,
              equipe_id: 1,
            },
            {
              id: 302,
              date: "2026-01-06",
              demi_journee: "19-07",
              type_horaire_id: 11,
              type_horaire_code: "AD",
              type_horaire_nom: "Astreinte Dimanche",
              type_horaire_couleur: "#db2777",
              heure_debut: "16:15:00",
              heure_fin: "07:45:00",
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

    const onCellClick = vi.fn();
    render(<CalendarGrid grid={grid} onCellClick={onCellClick} />);

    // AS (18:45–07:00 le 05/01) : débordement 18:45–19:00 collé à droite en 05/01 J + plein cadre en 05/01 N
    const asSpillBtn = screen.getByRole("button", {
      name: "Marc Durand - 05/01/2026 - 07-19 - AS (18:45–19:00)",
    });
    expect(asSpillBtn.style.right).toBe("0%");
    expect(parseFloat(asSpillBtn.style.width)).toBeCloseTo((15 / 720) * 100, 3);

    const asBtn = screen.getByRole("button", { name: "Marc Durand - 05/01/2026 - 19-07 - AS" });
    expect(asBtn.style.left).toBe("0%");
    expect(asBtn.style.width).toBe("100%");
    expect(within(asBtn).getByText("AS")).toBeInTheDocument();

    // AD (16:15–07:45 le 06/01) : 16:15–19:00 sur 06/01 J + plein cadre sur 06/01 N + 07:00–07:45 sur 07/01 J
    const adPreSpillBtn = screen.getByRole("button", {
      name: "Marc Durand - 06/01/2026 - 07-19 - AD (16:15–19:00)",
    });
    expect(parseFloat(adPreSpillBtn.style.left)).toBeCloseTo((555 / 720) * 100, 2);
    expect(parseFloat(adPreSpillBtn.style.width)).toBeCloseTo((165 / 720) * 100, 2);

    const adBtn = screen.getByRole("button", { name: "Marc Durand - 06/01/2026 - 19-07 - AD" });
    expect(adBtn.style.left).toBe("0%");
    expect(adBtn.style.width).toBe("100%");
    expect(within(adBtn).getByText("AD")).toBeInTheDocument();

    const adPostSpillBtn = screen.getByRole("button", {
      name: "Marc Durand - 07/01/2026 - 07-19 - AD (07:00–07:45)",
    });
    expect(adPostSpillBtn.style.left).toBe("0%");
    expect(parseFloat(adPostSpillBtn.style.width)).toBeCloseTo(6.25, 2);

    // Cliquer sur le débordement AD 16:15–19:00 ouvre l'édition sur l'assignment d'origine (06/01 19-07)
    fireEvent.click(adPreSpillBtn);
    expect(onCellClick).toHaveBeenCalledTimes(1);
    expect(onCellClick.mock.calls[0][1]).toBe("2026-01-06");
    expect(onCellClick.mock.calls[0][2]).toBe("19-07");
    expect(onCellClick.mock.calls[0][3]).toMatchObject({ id: 302, type_horaire_code: "AD" });

    // Libellé département dans le flux normal (pas absolute) avec maxHeight explicite = 22px pour 1 ligne
    const deptLabel = screen.getByText(longDeptName);
    const deptTd = deptLabel.closest("td")!;
    expect(deptTd).toHaveAttribute("title", longDeptName);
    const deptWrapper = deptLabel.parentElement!;
    expect(deptWrapper.className).not.toContain("absolute");
    expect(deptLabel.style.maxHeight).toBe("22px");
    expect(deptLabel.className).toContain("overflow-hidden");
    expect(deptLabel.className).toContain("text-ellipsis");
    expect(deptLabel.className).toContain("whitespace-nowrap");
  });

  it("garde l'entête dates/demi-journées sticky avec des tons opaques et verrouille le viewport uniquement en vue planning", async () => {
    const grid = makeGrid({
      period: "custom",
      reference_date: "2026-12-02",
      period_start: "2026-12-01",
      period_end: "2026-12-06",
      holidays: [{ date: "2026-12-03", nom: "Fête test" }],
      rows: [
        {
          user_id: 1,
          matricule: "A01",
          nom: "Durand",
          prenom: "Marc",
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
          assignments: [],
        },
      ],
    });

    const { container, unmount } = render(<CalendarGrid grid={grid} />);
    const scrollContainer = container.firstElementChild as HTMLDivElement;
    expect(scrollContainer.className).toContain("overflow-auto");
    expect(scrollContainer.className).toContain("max-h-full");

    const thead = container.querySelector("thead")!;
    expect(thead.className).toContain("sticky");
    expect(thead.className).toContain("top-0");
    expect(thead.className).toContain("z-30");

    const cornerHeaders = thead.querySelectorAll('tr:first-child th[rowspan="2"]');
    expect(cornerHeaders).toHaveLength(4);
    for (const th of cornerHeaders) {
      expect(th.className).toContain("sticky");
      expect(th.className).toContain("z-40");
    }

    const holidayTh = screen.getByText("Jeu 03/12/26");
    const weekendTh = screen.getByText("Sam 05/12/26");
    expect(holidayTh.className).toContain("bg-amber-200");
    expect(holidayTh.className).not.toContain("bg-amber-200/");
    expect(weekendTh.className).toContain("bg-slate-200");
    expect(weekendTh.className).not.toContain("bg-slate-200/");

    const subHeaders = thead.querySelectorAll("tr:nth-child(2) th");
    // Jeu 03/12/26 = index 2 (slots 4 et 5), Sam 05/12/26 = index 4 (slots 8 et 9)
    expect(subHeaders[4].className).toContain("bg-amber-100");
    expect(subHeaders[4].className).not.toContain("bg-amber-200/");
    expect(subHeaders[8].className).toContain("bg-slate-200");
    expect(subHeaders[8].className).not.toContain("bg-slate-200/");
    unmount();

    const adminUser = makeUser({ role: "admin" });
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: adminUser,
    };
    window.localStorage.setItem("planning_pe_refresh_token", "refresh-admin");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
      if (url.endsWith("/api/v1/auth/refresh")) return jsonResponse(tokenPayload, 200);
      if (url.endsWith("/api/v1/planning/meta")) return jsonResponse(makeMeta(), 200);
      if (url.includes("/api/v1/planning/departement")) return jsonResponse(grid, 200);
      if (url.includes("/api/v1/transport")) return jsonResponse([], 200);
      if (url.includes("/api/v1/base-vie")) return jsonResponse([], 200);
      return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
    });

    const pageRender = renderPlanning();
    await screen.findByText("Jeu 03/12/26");
    const rootDiv = pageRender.container.firstElementChild as HTMLDivElement;
    expect(rootDiv.className).toContain("h-screen");
    expect(rootDiv.className).toContain("overflow-hidden");

    const filtersBtn = screen.getByRole("button", { name: /Filtres/i });
    fireEvent.click(filtersBtn);
    const viewSelect = await screen.findByLabelText("Type de planning");

    fireEvent.change(viewSelect, { target: { value: "transport" } });
    await waitFor(() => {
      const classes = rootDiv.className.split(/\s+/);
      expect(classes).toContain("min-h-screen");
      expect(classes).not.toContain("h-screen");
      expect(classes).not.toContain("overflow-hidden");
    });

    fireEvent.change(viewSelect, { target: { value: "base_vie" } });
    await waitFor(() => {
      const classes = rootDiv.className.split(/\s+/);
      expect(classes).toContain("min-h-screen");
      expect(classes).not.toContain("h-screen");
      expect(classes).not.toContain("overflow-hidden");
      expect(screen.queryByRole("status")).not.toBeInTheDocument();
    });
  });
});

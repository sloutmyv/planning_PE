import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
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

    expect(screen.getByText("Mar 01")).toBeInTheDocument();
    expect(screen.getByText("Mer 02")).toBeInTheDocument();
    expect(screen.getByText("Jeu 03")).toBeInTheDocument();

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
});

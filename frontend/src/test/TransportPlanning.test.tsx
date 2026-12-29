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
    equipe_id: 100,
    departement_id: 10,
    service_id: 1,
    ...overrides,
  };
}

function makeMeta(): PlanningMeta {
  return {
    services: [{ id: 1, code: "PROD", nom: "Production" }],
    departements: [{ id: 10, code: "CENTRALE", nom: "Centrale", service_id: 1, ordre: 1 }],
    equipes: [
      {
        id: 100,
        nom: "Équipe A",
        departement_id: 10,
        service_id: 1,
        couleur: "#2563eb",
        ordre: 1,
      },
    ],
    postes: [{ id: 1, nom: "Chef de quart" }],
    shift_types: [
      {
        id: 1,
        code: "JTC",
        nom: "Jour conduite",
        couleur: "#0ea5e9",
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
        arret_navette_id: 10,
      },
    ],
    arrets_navette: [
      { id: 10, nom: "Boulari", service_id: 1 },
      { id: 11, nom: "Koutio", service_id: 1 },
    ],
    trajets: [
      { id: 2, nom: "NOUMEA-KOUTIO", direction: "vers_centrale", service_id: 1 },
      { id: 3, nom: "KOUTIO-NOUMEA", direction: "vers_domicile", service_id: 1 },
    ],
    default_service_id: 1,
    default_departement_id: 10,
  };
}

function makeGrid(): PlanningGrid {
  return {
    period: "1w",
    reference_date: "2026-12-21",
    period_start: "2026-12-21",
    period_end: "2026-12-22",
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
        arret_navette: "Boulari",
        assignments: [
          {
            id: 101,
            date: "2026-12-21",
            demi_journee: "07-19",
            type_horaire_id: 1,
            type_horaire_code: "JTC",
            type_horaire_nom: "Jour conduite",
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
            date: "2026-12-21",
            demi_journee: "19-07",
            type_horaire_id: 1,
            type_horaire_code: "NTC",
            type_horaire_nom: "Nuit conduite",
            type_horaire_couleur: "#1e293b",
            heure_debut: "19:00",
            heure_fin: "07:00",
            statut: "planifie",
            is_manual: false,
            override_reason: null,
            poste_id: 1,
            equipe_id: 100,
          },
        ],
        transports: [
          {
            id: 501,
            date: "2026-12-21",
            type: "aller",
            arret_navette_id: 10,
            arret_navette_nom: "Boulari",
            trajet_id: 2,
            trajet_nom: "NOUMEA-KOUTIO",
            heure_estimee: "04:45:00",
            heure_sur_site: "07:00:00",
            display_date: "2026-12-21",
            display_demi_journee: "07-19",
            statut: "planifie",
          },
          {
            id: 502,
            date: "2026-12-22",
            type: "retour",
            arret_navette_id: 10,
            arret_navette_nom: "Boulari",
            trajet_id: 3,
            trajet_nom: "KOUTIO-NOUMEA",
            heure_estimee: "09:15:00",
            heure_sur_site: "07:00:00",
            display_date: "2026-12-21",
            display_demi_journee: "19-07",
            statut: "confirme",
          },
        ],
      },
    ],
    deviations: [],
  };
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderAt(initialEntry: string) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("Transport intégré au Planning (flèches ↑ gauche / ↓ droite, édition et ajout manuel)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("positionne ↑ en haut à gauche et ↓ en haut à droite, retire Listes/Générer de la toolbar et édite au clic", async () => {
    const user = makeUser({ role: "manager" });
    let putBody: Record<string, unknown> | null = null;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const urlStr = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      if (urlStr.endsWith("/api/v1/auth/refresh")) {
        const tokenPayload: TokenResponse = {
          access_token: "token-test",
          token_type: "bearer",
          expires_in: 900,
          user,
        };
        return jsonResponse(tokenPayload, 200);
      }
      if (urlStr.endsWith("/api/v1/planning/meta")) return jsonResponse(makeMeta(), 200);
      if (urlStr.includes("/api/v1/planning/departement")) return jsonResponse(makeGrid(), 200);
      if (urlStr.endsWith("/api/v1/transport/501") && method === "PUT") {
        putBody = JSON.parse(String(init?.body)) as Record<string, unknown>;
        return jsonResponse({ ...makeGrid().rows[0].transports![0], ...putBody }, 200);
      }
      return jsonResponse({ detail: `Unexpected: ${method} ${urlStr}` }, 500);
    });

    renderAt("/planning?period=1w&date=2026-12-21");

    const toggle = await screen.findByLabelText(/Afficher transports/i);
    expect(toggle).not.toBeChecked();
    expect(screen.queryByTestId("transport-indicator")).not.toBeInTheDocument();

    fireEvent.click(toggle);
    expect(toggle).toBeChecked();

    // Les boutons Listes journalières et Générer transports ne sont plus sur /planning
    expect(screen.queryByRole("button", { name: "Listes journalières" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Générer transports" })).not.toBeInTheDocument();

    const allerSlot = await screen.findByTestId("transport-slot-aller");
    const retourSlot = await screen.findByTestId("transport-slot-retour");
    expect(allerSlot).toHaveClass("top-0", "left-0");
    expect(retourSlot).toHaveClass("top-0", "right-0");

    const allerBtn = within(allerSlot).getByTestId("transport-indicator");
    const retourBtn = within(retourSlot).getByTestId("transport-indicator");
    expect(allerBtn).toHaveAttribute("data-transport-type", "aller");
    expect(retourBtn).toHaveAttribute("data-transport-type", "retour");
    expect(allerBtn.getAttribute("title")).toMatch(/Vers service/i);
    expect(retourBtn.getAttribute("title")).toMatch(/Vers domicile/i);
    expect(retourBtn.getAttribute("title")).toMatch(/22\/12/);

    fireEvent.click(allerBtn);
    const dialog = await screen.findByRole("dialog", { name: "Navette vers service" });
    fireEvent.change(within(dialog).getByLabelText("Statut"), {
      target: { value: "confirme" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => {
      expect(putBody).toEqual({
        statut: "confirme",
        heure_estimee: "04:45",
        heure_sur_site: "07:00",
        commentaire: null,
      });
    });
  });

  it("ouvre AddTransportModal via Ajouter → Une navette et envoie POST /api/v1/transport", async () => {
    const user = makeUser({ role: "admin" });
    let postBody: Record<string, unknown> | null = null;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const urlStr = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      if (urlStr.endsWith("/api/v1/auth/refresh")) {
        const tokenPayload: TokenResponse = {
          access_token: "token-test",
          token_type: "bearer",
          expires_in: 900,
          user,
        };
        return jsonResponse(tokenPayload, 200);
      }
      if (urlStr.endsWith("/api/v1/planning/meta")) return jsonResponse(makeMeta(), 200);
      if (urlStr.includes("/api/v1/planning/departement")) return jsonResponse(makeGrid(), 200);
      if (urlStr.endsWith("/api/v1/transport") && method === "POST") {
        postBody = JSON.parse(String(init?.body)) as Record<string, unknown>;
        return jsonResponse(
          {
            id: 999,
            user_id: 1,
            service_id: 1,
            date: "2026-12-22",
            type: "retour",
            arret_navette_id: 10,
            arret_navette_nom: "Boulari",
            trajet_id: null,
            trajet_nom: null,
            statut: "planifie",
            heure_estimee: "07:45:00",
            heure_sur_site: "07:00:00",
            display_date: "2026-12-21",
            display_demi_journee: "19-07",
            is_manual: true,
            commentaire: "Retour spécial",
          },
          201,
        );
      }
      return jsonResponse({ detail: `Unexpected: ${method} ${urlStr}` }, 500);
    });

    renderAt("/planning?period=1w&date=2026-12-21");

    const addBtn = await screen.findByRole("button", { name: "Ajouter" });
    fireEvent.click(addBtn);
    fireEvent.click(screen.getByRole("menuitem", { name: "Une navette" }));

    const dialog = await screen.findByRole("dialog", { name: "Ajouter une navette" });
    fireEvent.change(within(dialog).getByLabelText(/Agent/i), { target: { value: "1" } });
    // L'arrêt habituel de l'agent est pré-sélectionné
    expect(within(dialog).getByLabelText(/Arrêt navette/i)).toHaveValue("10");

    fireEvent.change(within(dialog).getByLabelText(/Date de la navette/i), {
      target: { value: "2026-12-22" },
    });
    fireEvent.change(within(dialog).getByLabelText(/Sens/i), {
      target: { value: "retour" },
    });
    fireEvent.change(within(dialog).getByLabelText(/Heure de départ du service/i), {
      target: { value: "07:00" },
    });
    fireEvent.change(within(dialog).getByLabelText(/Heure de passage/i), {
      target: { value: "07:45" },
    });
    fireEvent.change(within(dialog).getByLabelText(/Commentaire/i), {
      target: { value: "Retour spécial" },
    });

    expect(
      within(dialog).getByText(/Affiché sur la nuit de la veille \(21\/12\/2026\)/i),
    ).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole("button", { name: "Ajouter la navette" }));

    await waitFor(() => {
      expect(postBody).toEqual({
        user_id: 1,
        service_id: 1,
        date: "2026-12-22",
        type: "retour",
        arret_navette_id: 10,
        trajet_id: null,
        heure_sur_site: "07:00",
        heure_estimee: "07:45",
        display_date: "2026-12-21",
        display_demi_journee: "19-07",
        commentaire: "Retour spécial",
      });
    });
    expect(await screen.findByLabelText(/Afficher transports/i)).toBeChecked();
  });

  it("colore le fond de la cellule Agent en vert/orange/dégradé le jour J uniquement quand Afficher transports est coché", async () => {
    const now = new Date();
    const todayIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
    const user = makeUser({ role: "admin" });

    const gridToday: PlanningGrid = {
      period: "1w",
      reference_date: todayIso,
      period_start: todayIso,
      period_end: todayIso,
      service: { id: 1, code: "PROD", nom: "Production" },
      departement: { id: 10, code: "CENTRALE", nom: "Centrale", service_id: 1, ordre: 1 },
      rows: [
        {
          user_id: 1,
          matricule: "E1001",
          nom: "AllerOnly",
          prenom: "Alice",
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
          arret_navette: "Boulari",
          assignments: [],
          transports: [
            {
              id: 601,
              date: todayIso,
              type: "aller",
              arret_navette_id: 10,
              arret_navette_nom: "Boulari",
              trajet_id: 2,
              trajet_nom: "NOUMEA-KOUTIO",
              heure_estimee: "05:00:00",
              heure_sur_site: "07:00:00",
              display_date: todayIso,
              display_demi_journee: "07-19",
              statut: "planifie",
            },
          ],
        },
        {
          user_id: 2,
          matricule: "E1002",
          nom: "RetourOnly",
          prenom: "Bob",
          departement_id: 10,
          departement_nom: "Centrale",
          equipe_id: 100,
          equipe_nom: "Équipe A",
          equipe_couleur: "#2563eb",
          poste_id: 1,
          poste_nom: "Chef de quart",
          poste_ordre: 2,
          can_edit: true,
          n_chambre: null,
          arret_navette: "Boulari",
          assignments: [],
          transports: [
            {
              id: 602,
              date: todayIso,
              type: "retour",
              arret_navette_id: 10,
              arret_navette_nom: "Boulari",
              trajet_id: 3,
              trajet_nom: "KOUTIO-NOUMEA",
              heure_estimee: "16:30:00",
              heure_sur_site: "16:15:00",
              display_date: todayIso,
              display_demi_journee: "07-19",
              statut: "confirme",
            },
          ],
        },
        {
          user_id: 3,
          matricule: "E1003",
          nom: "BothWay",
          prenom: "Chloe",
          departement_id: 10,
          departement_nom: "Centrale",
          equipe_id: 100,
          equipe_nom: "Équipe A",
          equipe_couleur: "#2563eb",
          poste_id: 1,
          poste_nom: "Chef de quart",
          poste_ordre: 3,
          can_edit: true,
          n_chambre: null,
          arret_navette: "Boulari",
          assignments: [],
          transports: [
            {
              id: 603,
              date: todayIso,
              type: "aller",
              arret_navette_id: 10,
              arret_navette_nom: "Boulari",
              trajet_id: 2,
              trajet_nom: "NOUMEA-KOUTIO",
              heure_estimee: "05:00:00",
              heure_sur_site: "07:00:00",
              display_date: todayIso,
              display_demi_journee: "07-19",
              statut: "planifie",
            },
            {
              id: 604,
              date: todayIso,
              type: "retour",
              arret_navette_id: 10,
              arret_navette_nom: "Boulari",
              trajet_id: 3,
              trajet_nom: "KOUTIO-NOUMEA",
              heure_estimee: "16:30:00",
              heure_sur_site: "16:15:00",
              display_date: todayIso,
              display_demi_journee: "07-19",
              statut: "planifie",
            },
          ],
        },
        {
          user_id: 4,
          matricule: "E1004",
          nom: "NoTrip",
          prenom: "David",
          departement_id: 10,
          departement_nom: "Centrale",
          equipe_id: 100,
          equipe_nom: "Équipe A",
          equipe_couleur: "#2563eb",
          poste_id: 1,
          poste_nom: "Chef de quart",
          poste_ordre: 4,
          can_edit: true,
          n_chambre: null,
          arret_navette: null,
          assignments: [],
          transports: [],
        },
      ],
      deviations: [],
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const urlStr = typeof input === "string" ? input : input.toString();
      if (urlStr.endsWith("/api/v1/auth/refresh")) {
        const tokenPayload: TokenResponse = {
          access_token: "token-test",
          token_type: "bearer",
          expires_in: 900,
          user,
        };
        return jsonResponse(tokenPayload, 200);
      }
      if (urlStr.endsWith("/api/v1/planning/meta")) return jsonResponse(makeMeta(), 200);
      if (urlStr.includes("/api/v1/planning/departement")) return jsonResponse(gridToday, 200);
      return jsonResponse({ detail: `Unexpected: ${urlStr}` }, 500);
    });

    renderAt(`/planning?period=1j&date=${todayIso}`);

    const allerCell = (await screen.findByText("Alice AllerOnly")).closest("td")!;
    const retourCell = screen.getByText("Bob RetourOnly").closest("td")!;
    const bothCell = screen.getByText("Chloe BothWay").closest("td")!;
    const noneCell = screen.getByText("David NoTrip").closest("td")!;

    // Avant de cocher « Afficher transports », tout reste neutre (bg-white)
    for (const cell of [allerCell, retourCell, bothCell, noneCell]) {
      expect(cell).toHaveClass("bg-white");
      expect(cell).not.toHaveAttribute("data-today-transport");
    }

    fireEvent.click(screen.getByLabelText(/Afficher transports/i));

    expect(allerCell).toHaveAttribute("data-today-transport", "aller");
    expect(allerCell).toHaveClass("bg-emerald-100");
    expect(retourCell).toHaveAttribute("data-today-transport", "retour");
    expect(retourCell).toHaveClass("bg-orange-100");
    expect(bothCell).toHaveAttribute("data-today-transport", "both");
    expect(bothCell).toHaveClass("from-emerald-100", "to-orange-100");
    expect(noneCell).not.toHaveAttribute("data-today-transport");
    expect(noneCell).toHaveClass("bg-white");
  });
});

import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import CalendarGrid from "../components/planning/CalendarGrid";
import { AuthProvider } from "../context/AuthContext";
import type { AuthUser, TokenResponse } from "../lib/api";
import type { PlanningGrid, PlanningMeta } from "../lib/planningApi";
import type { TransportGenerateResult, TransportItem } from "../lib/transportApi";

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
        departement_id: 10,
        service_id: 1,
        couleur: "#16a34a",
        ordre: 2,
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
    period_end: "2026-12-23",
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
        ],
        transports: [
          {
            id: 501,
            date: "2026-12-21",
            type: "aller",
            arret_navette_id: 10,
            arret_navette_nom: "Boulari",
            trajet_id: 2,
            trajet_nom: "Navette Sud",
            heure_estimee: "06:15:00",
            statut: "planifie",
          },
          {
            id: 502,
            date: "2026-12-21",
            type: "retour",
            arret_navette_id: 10,
            arret_navette_nom: "Boulari",
            trajet_id: 3,
            trajet_nom: "Navette Retour",
            heure_estimee: "19:30:00",
            statut: "confirme",
          },
        ],
      },
    ],
    deviations: [],
    ...overrides,
  };
}

function makeTransportItems(): TransportItem[] {
  return [
    {
      id: 11,
      user_id: 1,
      user_matricule: "E1001",
      user_nom: "Dupont",
      user_prenom: "Jean",
      equipe_id: 100,
      equipe_nom: "Équipe A",
      service_id: 1,
      service_nom: "Production",
      date: "2026-12-21",
      type: "aller",
      arret_navette_id: 10,
      arret_navette_nom: "Boulari",
      trajet_id: 2,
      trajet_nom: "Navette Sud",
      statut: "planifie",
      heure_estimee: "06:15:00",
      is_manual: false,
      commentaire: null,
      created_at: "2026-12-20T00:00:00Z",
      updated_at: "2026-12-20T00:00:00Z",
    },
    {
      id: 12,
      user_id: 1,
      user_matricule: "E1001",
      user_nom: "Dupont",
      user_prenom: "Jean",
      equipe_id: 100,
      equipe_nom: "Équipe A",
      service_id: 1,
      service_nom: "Production",
      date: "2026-12-21",
      type: "retour",
      arret_navette_id: 10,
      arret_navette_nom: "Boulari",
      trajet_id: null,
      trajet_nom: null,
      statut: "confirme",
      heure_estimee: "19:30:00",
      is_manual: true,
      commentaire: "Déposé devant l'accueil",
      created_at: "2026-12-20T00:00:00Z",
      updated_at: "2026-12-20T00:00:00Z",
    },
  ];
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

describe("TransportPlanning (Bloc 6.2)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("affiche la vue transport dans /planning en sélectionnant Planning transport", async () => {
    const user = makeUser({ role: "manager" });
    const items = makeTransportItems();

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const urlStr = typeof input === "string" ? input : input.toString();
      if (urlStr.endsWith("/api/v1/auth/refresh")) {
        const tokenPayload: TokenResponse = {
          access_token: "token-test",
          token_type: "bearer",
          expires_in: 900,
          user,
        };
        return jsonResponse(tokenPayload);
      }
      if (urlStr.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta());
      }
      if (urlStr.includes("/api/v1/planning/departement")) {
        return jsonResponse(makeGrid());
      }
      if (urlStr.includes("/api/v1/transport")) {
        return jsonResponse(items);
      }
      return jsonResponse({ detail: `Unexpected URL: ${urlStr}` }, 500);
    });

    renderAt("/planning?service_id=1");

    const toggleButton = await screen.findByRole("button", { name: /Filtres/i });
    fireEvent.click(toggleButton);

    const viewModeSelect = screen.getByLabelText("Type de planning");
    fireEvent.change(viewModeSelect, { target: { value: "transport" } });

    const region = await screen.findByRole("region", { name: "Planning transport" });
    expect(await within(region).findAllByText("Jean Dupont")).toHaveLength(2);
    expect(within(region).getByText("Navette Sud")).toBeInTheDocument();
    expect(within(region).getByText("Manuel")).toBeInTheDocument();
    expect(within(region).getByText("06:15")).toBeInTheDocument();
    expect(within(region).getByText("19:30")).toBeInTheDocument();
    expect(
      within(region).getByRole("button", { name: "Générer les transports" }),
    ).toBeInTheDocument();
  });

  it("affiche la page dédiée /transport et permet la mise à jour rapide du statut", async () => {
    const user = makeUser({ role: "manager" });
    let items = makeTransportItems();
    const putPayloads: { url: string; body: unknown }[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const urlStr = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (urlStr.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse({
          access_token: "token-test",
          token_type: "bearer",
          expires_in: 900,
          user,
        });
      }
      if (urlStr.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta());
      }
      if (method === "GET" && urlStr.includes("/api/v1/transport")) {
        return jsonResponse(items);
      }
      if (method === "PUT" && /\/api\/v1\/transport\/(\d+)$/.test(urlStr)) {
        const body = JSON.parse(String(init?.body ?? "{}")) as { statut: TransportItem["statut"] };
        putPayloads.push({ url: urlStr, body });
        const id = Number(urlStr.split("/").pop());
        items = items.map((item) => (item.id === id ? { ...item, statut: body.statut } : item));
        const updated = items.find((item) => item.id === id)!;
        return jsonResponse(updated);
      }
      return jsonResponse({ detail: `Unexpected ${method} ${urlStr}` }, 500);
    });

    renderAt("/transport");

    expect(await screen.findByRole("heading", { name: "Transport" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Retour Planning/i })).toHaveAttribute(
      "href",
      "/planning",
    );

    const statusGroups = await screen.findAllByRole("group", {
      name: "Statut du transport de Jean Dupont",
    });
    expect(statusGroups).toHaveLength(2);

    const confirmButton = within(statusGroups[0]).getByRole("button", { name: "Confirmé" });
    fireEvent.click(confirmButton);

    await waitFor(() => {
      expect(putPayloads).toHaveLength(1);
      expect(putPayloads[0].url).toContain("/api/v1/transport/11");
      expect(putPayloads[0].body).toEqual({ statut: "confirme" });
    });

    await waitFor(() => {
      expect(confirmButton).toHaveAttribute("aria-pressed", "true");
    });
  });

  it("gère la modale Générer les transports en 2 étapes avec invalidation de l'aperçu", async () => {
    const user = makeUser({ role: "admin" });
    const generateCalls: Record<string, unknown>[] = [];
    let getTransportCount = 0;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const urlStr = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (urlStr.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse({
          access_token: "token-test",
          token_type: "bearer",
          expires_in: 900,
          user,
        });
      }
      if (urlStr.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta());
      }
      if (method === "GET" && urlStr.includes("/api/v1/transport")) {
        getTransportCount += 1;
        return jsonResponse(makeTransportItems());
      }
      if (method === "POST" && urlStr.endsWith("/api/v1/transport/generate")) {
        const payload = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        generateCalls.push(payload);
        const response: TransportGenerateResult = {
          service_id: Number(payload.service_id),
          date_debut: String(payload.date_debut),
          date_fin: String(payload.date_fin),
          dry_run: Boolean(payload.dry_run),
          to_create: 4,
          to_update: 1,
          to_delete: 0,
          preserved: 2,
          skipped_no_arret: 1,
          total_targeted: 8,
        };
        return jsonResponse(response);
      }
      return jsonResponse({ detail: `Unexpected ${method} ${urlStr}` }, 500);
    });

    renderAt("/transport");

    const generateButton = await screen.findByRole("button", { name: "Générer les transports" });
    fireEvent.click(generateButton);

    const dialog = screen.getByRole("dialog", { name: "Générer les transports" });
    const applyButton = within(dialog).getByRole("button", { name: "Appliquer" });
    const previewButton = within(dialog).getByRole("button", { name: "Aperçu" });

    expect(applyButton).toBeDisabled();

    // Étape 1 : Aperçu
    fireEvent.click(previewButton);

    await waitFor(() => {
      expect(within(dialog).getByText("À créer")).toBeInTheDocument();
    });
    expect(within(dialog).getByText("4")).toBeInTheDocument();
    expect(within(dialog).getByText("À mettre à jour")).toBeInTheDocument();
    expect(within(dialog).getByText("Préservés")).toBeInTheDocument();
    expect(within(dialog).getByText("Sans arrêt affecté")).toBeInTheDocument();
    expect(applyButton).toBeEnabled();
    expect(generateCalls[0]).toMatchObject({
      dry_run: true,
      conserver_modifications: true,
      service_id: 1,
    });

    // Modification d'une date -> invalide l'aperçu
    const dateDebutInput = within(dialog).getByLabelText("Date début");
    fireEvent.change(dateDebutInput, { target: { value: "2026-12-22" } });
    expect(applyButton).toBeDisabled();
    expect(within(dialog).queryByText("À créer")).not.toBeInTheDocument();

    // Nouvel aperçu puis Appliquer
    fireEvent.click(previewButton);
    await waitFor(() => {
      expect(applyButton).toBeEnabled();
    });

    const beforeApplyFetchCount = getTransportCount;
    fireEvent.click(applyButton);

    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "Générer les transports" })).not.toBeInTheDocument();
    });

    expect(generateCalls).toHaveLength(3);
    expect(generateCalls[2]).toMatchObject({
      dry_run: false,
      date_debut: "2026-12-22",
      conserver_modifications: true,
    });
    expect(getTransportCount).toBeGreaterThan(beforeApplyFetchCount);
  });

  it("affiche l'indicateur Bus dans CalendarGrid quand row.transports est renseigné", () => {
    render(<CalendarGrid grid={makeGrid()} />);

    const indicators = screen.getAllByTestId("transport-indicator");
    expect(indicators).toHaveLength(1);
    expect(indicators[0]).toHaveAttribute(
      "title",
      "Aller — Boulari (Navette Sud) à 06:15 | Retour — Boulari (Navette Retour) à 19:30",
    );
    expect(indicators[0]).toHaveAttribute(
      "aria-label",
      "Aller — Boulari (Navette Sud) à 06:15 | Retour — Boulari (Navette Retour) à 19:30",
    );
  });
});

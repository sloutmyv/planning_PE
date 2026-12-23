import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type { Agent, PaginatedResponse, Service } from "../lib/adminApi";
import type { AuthUser, TokenResponse } from "../lib/api";
import type {
  AffectationAgentArret,
  ArretNavette,
  Trajet,
  TransportConfig,
} from "../lib/transportApi";

function makeAdminUser(): AuthUser {
  return {
    id: 1,
    matricule: "ADMIN1",
    nom: "Martin",
    prenom: "Claire",
    email: "c.martin@planning-pe.local",
    role: "admin",
    statut: "encadrant",
    type_agent: "enercal",
    acces_planning: "ecriture_tout",
    equipe_id: null,
    departement_id: null,
    service_id: 1,
  };
}

function makeTokenResponse(): TokenResponse {
  return {
    access_token: "access-token-admin",
    token_type: "bearer",
    expires_in: 900,
    user: makeAdminUser(),
  };
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function paginated<T>(items: T[], pageSize = 20): PaginatedResponse<T> {
  return {
    items,
    total: items.length,
    page: 1,
    page_size: pageSize,
    pages: 1,
  };
}

function renderWithRouter(initialEntry: string) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </MemoryRouter>,
  );
}

const SERVICES: Service[] = [
  {
    id: 1,
    code: "NOU",
    nom: "Centrale Nouméa",
    fuseau_horaire: "Pacific/Noumea",
    adresse: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: 2,
    code: "PRO",
    nom: "Centrale Prony",
    fuseau_horaire: "Pacific/Noumea",
    adresse: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
];

const AGENTS: Agent[] = [
  {
    id: 10,
    matricule: "AG010",
    nom: "Dupont",
    prenom: "Jean",
    email: "j.dupont@planning-pe.local",
    telephone: null,
    role: "agent",
    statut: "executant",
    type_agent: "enercal",
    acces_planning: "lecture_seul",
    date_depart: null,
    service_id: 1,
    service_nom: "Centrale Nouméa",
    departement_id: null,
    departement_nom: null,
    equipe_id: null,
    equipe_nom: null,
    is_local_account: true,
    is_active: true,
    is_vacant_placeholder: false,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
  {
    id: 99,
    matricule: "POSTE_VACANT",
    nom: "Vacant",
    prenom: "Poste",
    email: null,
    telephone: null,
    role: "agent",
    statut: "executant",
    type_agent: "enercal",
    acces_planning: "lecture_seul",
    date_depart: null,
    service_id: 1,
    service_nom: "Centrale Nouméa",
    departement_id: null,
    departement_nom: null,
    equipe_id: null,
    equipe_nom: null,
    is_local_account: true,
    is_active: true,
    is_vacant_placeholder: true,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  },
];

function makeInitialArrets(): ArretNavette[] {
  return [
    {
      id: 1,
      nom: "Gare Moselle",
      adresse: "Centre-ville",
      service_id: 1,
      service_nom: "Centrale Nouméa",
      service_code: "NOU",
      actif: true,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
    {
      id: 2,
      nom: "Place des Cocotiers",
      adresse: "Rue Sébastopol",
      service_id: 1,
      service_nom: "Centrale Nouméa",
      service_code: "NOU",
      actif: true,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
    {
      id: 3,
      nom: "Quai Prony",
      adresse: "Baie de Prony",
      service_id: 2,
      service_nom: "Centrale Prony",
      service_code: "PRO",
      actif: true,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
  ];
}

describe("Admin Transport — Référentiels (Bloc 6.1)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("affiche le lien Transport actif dans la sidebar et les 4 onglets", async () => {
    const arrets = makeInitialArrets();

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        return jsonResponse(paginated(SERVICES, 200), 200);
      }
      if (url.startsWith("/api/v1/admin/agents") && method === "GET") {
        return jsonResponse(paginated(AGENTS, 500), 200);
      }
      if (url.startsWith("/api/v1/admin/arrets-navette") && method === "GET") {
        return jsonResponse(paginated(arrets, 20), 200);
      }

      return jsonResponse({ detail: `Unexpected: ${method} ${url}` }, 500);
    });

    renderWithRouter("/admin/transport");

    expect(await screen.findByRole("heading", { name: "Transport" })).toBeInTheDocument();

    const sidebar = screen.getByRole("complementary", { name: "Navigation administration" });
    const transportLink = within(sidebar).getByRole("link", { name: "Transport" });
    expect(transportLink).toHaveAttribute("aria-current", "page");

    expect(screen.getByRole("tab", { name: "Arrêts navette" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Trajets" })).toBeInTheDocument();
    expect(
      screen.getByRole("tab", { name: "Affectations Agents → Arrêts" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Emails & Config" })).toBeInTheDocument();
  });

  it("crée et modifie un arrêt navette", async () => {
    const arrets = makeInitialArrets().slice(0, 1);
    const createdBodyHistory: unknown[] = [];
    const updatedBodyHistory: unknown[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        return jsonResponse(paginated(SERVICES, 200), 200);
      }
      if (url.startsWith("/api/v1/admin/agents") && method === "GET") {
        return jsonResponse(paginated(AGENTS, 500), 200);
      }
      if (url.startsWith("/api/v1/admin/arrets-navette") && method === "GET") {
        return jsonResponse(paginated(arrets, 20), 200);
      }
      if (url.endsWith("/api/v1/admin/arrets-navette") && method === "POST") {
        const body = JSON.parse(String(init?.body)) as {
          nom: string;
          adresse: string | null;
          service_id: number;
          actif: boolean;
        };
        createdBodyHistory.push(body);
        const svc = SERVICES.find((s) => s.id === body.service_id);
        const newArret: ArretNavette = {
          id: 10,
          nom: body.nom,
          adresse: body.adresse,
          service_id: body.service_id,
          service_nom: svc?.nom ?? null,
          service_code: svc?.code ?? "",
          actif: body.actif,
          created_at: "2026-01-02T00:00:00Z",
          updated_at: "2026-01-02T00:00:00Z",
        };
        arrets.push(newArret);
        return jsonResponse(newArret, 201);
      }
      if (url.endsWith("/api/v1/admin/arrets-navette/10") && method === "PUT") {
        const body = JSON.parse(String(init?.body)) as {
          nom: string;
          adresse: string | null;
          service_id: number;
          actif: boolean;
        };
        updatedBodyHistory.push(body);
        const idx = arrets.findIndex((a) => a.id === 10);
        const svc = SERVICES.find((s) => s.id === body.service_id);
        arrets[idx] = {
          ...arrets[idx],
          ...body,
          service_nom: svc?.nom ?? null,
          service_code: svc?.code ?? "",
        };
        return jsonResponse(arrets[idx], 200);
      }

      return jsonResponse({ detail: `Unexpected: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/transport");

    expect(await screen.findByText("Gare Moselle")).toBeInTheDocument();

    // Création
    await user.click(screen.getByRole("button", { name: "Nouvel arrêt" }));
    const createDialog = screen.getByRole("dialog", { name: "Nouvel arrêt navette" });
    await user.selectOptions(within(createDialog).getByLabelText(/Service/), "1");
    await user.type(within(createDialog).getByLabelText(/Nom/), "Anse Vata");
    await user.type(within(createDialog).getByLabelText(/Adresse/), "Promenade Roger Laroque");
    await user.click(within(createDialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Anse Vata")).toBeInTheDocument();
    expect(createdBodyHistory[0]).toEqual({
      service_id: 1,
      nom: "Anse Vata",
      adresse: "Promenade Roger Laroque",
      actif: true,
    });

    // Modification
    const row = screen.getByText("Anse Vata").closest("tr");
    expect(row).not.toBeNull();
    await user.click(within(row!).getByRole("button", { name: "Modifier" }));

    const editDialog = screen.getByRole("dialog", { name: "Modifier l'arrêt navette" });
    const nomInput = within(editDialog).getByLabelText(/Nom/);
    await user.clear(nomInput);
    await user.type(nomInput, "Anse Vata Plage");
    await user.click(within(editDialog).getByRole("button", { name: "Enregistrer" }));

    expect(await screen.findByText("Anse Vata Plage")).toBeInTheDocument();
    expect(updatedBodyHistory[0]).toEqual({
      service_id: 1,
      nom: "Anse Vata Plage",
      adresse: "Promenade Roger Laroque",
      actif: true,
    });
  });

  it("crée un trajet avec ajout et réordonnancement ↑/↓ d'arrêts filtrés par service", async () => {
    const arrets = makeInitialArrets();
    const trajets: Trajet[] = [];
    let postedTrajetPayload: unknown = null;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        return jsonResponse(paginated(SERVICES, 200), 200);
      }
      if (url.startsWith("/api/v1/admin/agents") && method === "GET") {
        return jsonResponse(paginated(AGENTS, 500), 200);
      }
      if (url.startsWith("/api/v1/admin/arrets-navette") && method === "GET") {
        return jsonResponse(paginated(arrets, 500), 200);
      }
      if (url.startsWith("/api/v1/admin/trajets") && method === "GET") {
        return jsonResponse(paginated(trajets, 20), 200);
      }
      if (url.endsWith("/api/v1/admin/trajets") && method === "POST") {
        const body = JSON.parse(String(init?.body)) as {
          nom: string;
          direction: "vers_centrale" | "vers_domicile";
          heure_depart: string | null;
          arrets_ordonnes: number[];
          service_id: number;
          actif: boolean;
        };
        postedTrajetPayload = body;
        const created: Trajet = {
          id: 50,
          ...body,
          service_nom: "Centrale Nouméa",
          arrets_details: body.arrets_ordonnes.map((id) => {
            const a = arrets.find((item) => item.id === id)!;
            return {
              id: a.id,
              nom: a.nom,
              actif: a.actif,
            };
          }),
          created_at: "2026-01-02T00:00:00Z",
          updated_at: "2026-01-02T00:00:00Z",
        };
        trajets.push(created);
        return jsonResponse(created, 201);
      }

      return jsonResponse({ detail: `Unexpected: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/transport");

    await screen.findByText("Gare Moselle");
    await user.click(screen.getByRole("tab", { name: "Trajets" }));
    expect(await screen.findByText("Aucun trajet trouvé.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Nouveau trajet" }));
    const dialog = screen.getByRole("dialog", { name: "Nouveau trajet" });

    await user.selectOptions(within(dialog).getByLabelText(/Service/), "1");
    await user.type(within(dialog).getByLabelText(/Nom/), "Navette Matin");
    await user.type(within(dialog).getByLabelText(/Heure départ/), "06:15");

    // Quai Prony (service 2) ne doit pas être proposé dans le sélecteur pour le service 1
    const addSelect = within(dialog).getByLabelText("Sélectionner un arrêt à ajouter");
    expect(within(addSelect).queryByRole("option", { name: "Quai Prony" })).not.toBeInTheDocument();

    // Ajout des 2 arrêts du service 1
    await user.selectOptions(addSelect, "1");
    await user.click(within(dialog).getByRole("button", { name: /Ajouter l'arrêt/i }));
    await user.selectOptions(addSelect, "2");
    await user.click(within(dialog).getByRole("button", { name: /Ajouter l'arrêt/i }));

    // Réordonnancement : monter Place des Cocotiers en premier
    await user.click(within(dialog).getByRole("button", { name: "Monter Place des Cocotiers" }));

    // Descendre Place des Cocotiers puis le remonter pour vérifier les deux boutons ↑/↓
    await user.click(
      within(dialog).getByRole("button", { name: "Descendre Place des Cocotiers" }),
    );
    await user.click(within(dialog).getByRole("button", { name: "Monter Place des Cocotiers" }));

    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Navette Matin")).toBeInTheDocument();
    expect(postedTrajetPayload).toEqual({
      service_id: 1,
      nom: "Navette Matin",
      direction: "vers_centrale",
      heure_depart: "06:15",
      actif: true,
      arrets_ordonnes: [2, 1],
    });
  });

  it("crée une affectation agent → arrêt et affiche un conflit 409 CONFLICT_OVERLAP", async () => {
    const arrets = makeInitialArrets();
    const affectations: AffectationAgentArret[] = [];
    let attempt = 0;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        return jsonResponse(paginated(SERVICES, 200), 200);
      }
      if (url.startsWith("/api/v1/admin/agents") && method === "GET") {
        return jsonResponse(paginated(AGENTS, 500), 200);
      }
      if (url.startsWith("/api/v1/admin/arrets-navette") && method === "GET") {
        return jsonResponse(paginated(arrets, 500), 200);
      }
      if (url.startsWith("/api/v1/admin/affectations/agent-arret") && method === "GET") {
        return jsonResponse(paginated(affectations, 20), 200);
      }
      if (url.endsWith("/api/v1/admin/affectations/agent-arret") && method === "POST") {
        attempt += 1;
        if (attempt === 1) {
          return jsonResponse(
            {
              detail: "Chevauchement détecté pour cet agent sur la période demandée.",
              code: "CONFLICT_OVERLAP",
            },
            409,
          );
        }
        const body = JSON.parse(String(init?.body)) as {
          user_id: number;
          arret_navette_id: number;
          date_debut: string;
          date_fin: string | null;
        };
        const created: AffectationAgentArret = {
          id: 77,
          ...body,
          user_matricule: "AG010",
          user_nom: "Dupont",
          user_prenom: "Jean",
          arret_navette_nom: "Gare Moselle",
          service_id: 1,
          service_nom: "Centrale Nouméa",
          status: "active",
          active: true,
          created_at: "2026-01-02T00:00:00Z",
          updated_at: "2026-01-02T00:00:00Z",
        };
        affectations.push(created);
        return jsonResponse(created, 201);
      }

      return jsonResponse({ detail: `Unexpected: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/transport");

    await screen.findByText("Gare Moselle");
    await user.click(screen.getByRole("tab", { name: "Affectations Agents → Arrêts" }));
    expect(
      await screen.findByText("Aucune affectation agent → arrêt trouvée."),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Nouvelle affectation" }));
    const dialog = screen.getByRole("dialog", { name: "Nouvelle affectation agent → arrêt" });

    // POSTE_VACANT ne doit pas être proposé
    const agentSelect = within(dialog).getByLabelText(/Agent/);
    expect(within(agentSelect).queryByText(/POSTE_VACANT/)).not.toBeInTheDocument();

    await user.selectOptions(within(dialog).getByLabelText(/Service/), "1");
    await user.selectOptions(within(dialog).getByLabelText(/Arrêt navette/), "1");
    await user.selectOptions(agentSelect, "10");

    // 1re tentative -> 409 CONFLICT_OVERLAP
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    expect(
      await within(dialog).findByText(
        "Chevauchement détecté pour cet agent sur la période demandée.",
      ),
    ).toBeInTheDocument();

    // 2e tentative -> succès
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    await waitFor(() => {
      expect(screen.getByText("Jean Dupont")).toBeInTheDocument();
    });
  });

  it("enregistre la configuration emails d'un service", async () => {
    const configs: TransportConfig[] = [
      {
        id: 1,
        service_id: 1,
        service_code: "NOU",
        service_nom: "Centrale Nouméa",
        email_transporteur: "ancien@bus.nc",
        email_interne: "logistique@enercal.nc",
        actif: true,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];
    let putPayload: unknown = null;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        return jsonResponse(paginated(SERVICES, 200), 200);
      }
      if (url.startsWith("/api/v1/admin/agents") && method === "GET") {
        return jsonResponse(paginated(AGENTS, 500), 200);
      }
      if (url.startsWith("/api/v1/admin/arrets-navette") && method === "GET") {
        return jsonResponse(paginated(makeInitialArrets(), 20), 200);
      }
      if (url.endsWith("/api/v1/admin/transport/config") && method === "GET") {
        return jsonResponse(configs, 200);
      }
      if (url.endsWith("/api/v1/admin/transport/config/1") && method === "PUT") {
        const body = JSON.parse(String(init?.body)) as {
          email_transporteur: string | null;
          email_interne: string | null;
          actif: boolean;
        };
        putPayload = body;
        configs[0] = {
          ...configs[0],
          ...body,
          updated_at: "2026-01-03T00:00:00Z",
        };
        return jsonResponse(configs[0], 200);
      }

      return jsonResponse({ detail: `Unexpected: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/transport");

    await screen.findByText("Gare Moselle");
    await user.click(screen.getByRole("tab", { name: "Emails & Config" }));

    const card = await screen.findByRole("region", {
      name: "Configuration Centrale Nouméa",
    });

    const emailTransporteur = within(card).getByLabelText("Email transporteur");
    await user.clear(emailTransporteur);
    await user.type(emailTransporteur, "nouveau@bus.nc");

    await user.click(within(card).getByRole("button", { name: "Enregistrer" }));

    expect(await within(card).findByText("Configuration enregistrée.")).toBeInTheDocument();
    expect(putPayload).toEqual({
      email_transporteur: "nouveau@bus.nc",
      email_interne: "logistique@enercal.nc",
      actif: true,
    });
  });
});

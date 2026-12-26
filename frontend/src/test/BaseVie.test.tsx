import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type { Agent, PaginatedResponse, Service } from "../lib/adminApi";
import type { AuthUser, TokenResponse } from "../lib/api";
import type {
  AffectationAgentChambre,
  BaseVieGenerateResult,
  Chambre,
  MiseABlancItem,
} from "../lib/baseVieApi";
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

function makeServices(): Service[] {
  return [
    {
      id: 1,
      code: "PROD",
      nom: "Production",
      fuseau_horaire: "Pacific/Noumea",
      adresse: null,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
  ];
}

function makeAgents(): Agent[] {
  return [
    {
      id: 10,
      matricule: "E1010",
      nom: "Martin",
      prenom: "Luc",
      email: "l.martin@planning-pe.local",
      telephone: null,
      role: "agent",
      statut: "executant",
      type_agent: "enercal",
      acces_planning: "lecture_seul",
      date_depart: null,
      service_id: 1,
      service_nom: "Production",
      departement_id: 10,
      departement_nom: "Conduite",
      equipe_id: 100,
      equipe_nom: "Quart A",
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
      service_nom: "Production",
      departement_id: 10,
      departement_nom: "Conduite",
      equipe_id: 100,
      equipe_nom: "Quart A",
      is_local_account: true,
      is_active: true,
      is_vacant_placeholder: true,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
  ];
}

function makeChambres(): Chambre[] {
  return [
    {
      id: 101,
      nom: "Chambre 101",
      service_id: 1,
      service_nom: "Production",
      service_code: "PROD",
      actif: true,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
  ];
}

function makeAffectations(): AffectationAgentChambre[] {
  return [
    {
      id: 501,
      user_id: 10,
      user_matricule: "E1010",
      user_nom: "Martin",
      user_prenom: "Luc",
      service_id: 1,
      service_nom: "Production",
      chambre_id: 101,
      chambre_nom: "Chambre 101",
      date_debut: "2026-01-01",
      date_fin: null,
      status: "active",
      active: true,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
  ];
}

function makeMisesABlanc(): MiseABlancItem[] {
  return [
    {
      id: 1,
      chambre_id: 101,
      chambre_nom: "Chambre 101",
      service_id: 1,
      service_nom: "Production",
      user_id: 10,
      user_matricule: "E1010",
      user_nom: "Martin",
      user_prenom: "Luc",
      date: "2026-12-21",
      statut: "planifie",
      is_manual: false,
      commentaire: null,
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:00Z",
    },
    {
      id: 2,
      chambre_id: 102,
      chambre_nom: "Chambre 102",
      service_id: 1,
      service_nom: "Production",
      user_id: 11,
      user_matricule: "E1011",
      user_nom: "Bernard",
      user_prenom: "Sophie",
      date: "2026-12-22",
      statut: "realise",
      is_manual: true,
      commentaire: "Départ anticipé",
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:00Z",
    },
  ];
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
    postes: [{ id: 1, nom: "Opérateur" }],
    shift_types: [],
    agents: [
      {
        id: 10,
        matricule: "E1010",
        nom: "Martin",
        prenom: "Luc",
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

function makeGrid(): PlanningGrid {
  return {
    period: "1w",
    reference_date: "2026-12-21",
    period_start: "2026-12-21",
    period_end: "2026-12-27",
    service: { id: 1, code: "PROD", nom: "Production" },
    departement: { id: 10, code: "CENTRALE", nom: "Centrale", service_id: 1, ordre: 1 },
    rows: [],
    deviations: [],
  };
}

function paginate<T>(items: T[]): PaginatedResponse<T> {
  return {
    items,
    total: items.length,
    page: 1,
    page_size: 20,
    pages: 1,
  };
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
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

describe("Base Vie — Admin, Planning et Génération", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("affiche l'admin /admin/base-vie, crée une chambre et gère 409 CONFLICT_OVERLAP sur une affectation", async () => {
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: makeUser({ role: "admin" }),
    };

    const chambres = makeChambres();
    const affectations = makeAffectations();
    let createdChambreBody: Record<string, unknown> | null = null;
    let createAffAttempts = 0;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const urlStr = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (urlStr.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (urlStr.includes("/api/v1/admin/services")) {
        return jsonResponse(paginate(makeServices()), 200);
      }
      if (urlStr.includes("/api/v1/admin/agents")) {
        return jsonResponse(paginate(makeAgents()), 200);
      }
      if (urlStr.includes("/api/v1/admin/chambres") && method === "GET") {
        return jsonResponse(paginate(chambres), 200);
      }
      if (urlStr.endsWith("/api/v1/admin/chambres") && method === "POST") {
        createdChambreBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        const created: Chambre = {
          id: 102,
          nom: String(createdChambreBody.nom),
          service_id: Number(createdChambreBody.service_id),
          service_nom: "Production",
          service_code: "PROD",
          actif: Boolean(createdChambreBody.actif ?? true),
          created_at: "2026-12-01T00:00:00Z",
          updated_at: "2026-12-01T00:00:00Z",
        };
        chambres.push(created);
        return jsonResponse(created, 201);
      }
      if (urlStr.includes("/api/v1/admin/affectations/agent-chambre") && method === "GET") {
        return jsonResponse(paginate(affectations), 200);
      }
      if (urlStr.endsWith("/api/v1/admin/affectations/agent-chambre") && method === "POST") {
        createAffAttempts += 1;
        return jsonResponse(
          {
            code: "CONFLICT_OVERLAP",
            detail: "Chevauchement détecté pour cet agent sur la période.",
          },
          409,
        );
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${urlStr}` }, 500);
    });

    renderAt("/admin/base-vie");

    expect(await screen.findByText("Chambre 101")).toBeInTheDocument();

    // Créer une chambre
    fireEvent.click(screen.getByRole("button", { name: "Nouvelle chambre" }));
    const chambreDialog = await screen.findByRole("dialog", { name: "Nouvelle chambre" });
    fireEvent.change(within(chambreDialog).getByLabelText("Nom / numéro de chambre"), {
      target: { value: "Chambre 102" },
    });
    fireEvent.click(within(chambreDialog).getByRole("button", { name: "Créer" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(screen.getByText("Chambre 102")).toBeInTheDocument();
    });
    expect(createdChambreBody).toMatchObject({ nom: "Chambre 102", service_id: 1, actif: true });

    // Basculer sur l'onglet Affectations Agents → Chambres
    fireEvent.click(screen.getByRole("tab", { name: "Affectations Agents → Chambres" }));
    expect(await screen.findByText("Luc Martin")).toBeInTheDocument();

    // Vérifier exclusion de POSTE_VACANT et gestion 409 CONFLICT_OVERLAP
    fireEvent.click(screen.getByRole("button", { name: "Nouvelle affectation" }));
    const affDialog = await screen.findByRole("dialog", {
      name: "Nouvelle affectation agent → chambre",
    });
    const agentSelect = within(affDialog).getByLabelText("Agent");
    expect(within(agentSelect).queryByText(/POSTE_VACANT/)).not.toBeInTheDocument();

    fireEvent.change(agentSelect, { target: { value: "10" } });
    fireEvent.change(within(affDialog).getByLabelText("Chambre"), { target: { value: "101" } });
    fireEvent.change(within(affDialog).getByLabelText("Date de début"), {
      target: { value: "2026-06-01" },
    });
    fireEvent.click(within(affDialog).getByRole("button", { name: "Créer" }));

    expect(
      await within(affDialog).findByText(
        "Chevauchement détecté pour cet agent sur la période.",
      ),
    ).toBeInTheDocument();
    expect(createAffAttempts).toBe(1);
  });

  it("affiche /base-vie avec bascule Liste / Planning et changement rapide de statut", async () => {
    const tokenPayload: TokenResponse = {
      access_token: "token-manager",
      token_type: "bearer",
      expires_in: 900,
      user: makeUser({ role: "manager" }),
    };

    const items = makeMisesABlanc();
    let putBody: Record<string, unknown> | null = null;
    let putUrl: string | null = null;

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const urlStr = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (urlStr.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (urlStr.endsWith("/api/v1/planning/meta")) {
        return jsonResponse(makeMeta(), 200);
      }
      if (urlStr.includes("/api/v1/base-vie/mises-a-blanc") && method === "GET") {
        return jsonResponse(items, 200);
      }
      if (urlStr.includes("/api/v1/base-vie/mises-a-blanc/1") && method === "PUT") {
        putUrl = urlStr;
        putBody = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        const updated: MiseABlancItem = { ...items[0], statut: "realise" };
        return jsonResponse(updated, 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${urlStr}` }, 500);
    });

    renderAt("/base-vie");

    expect(await screen.findByText("Chambre 101")).toBeInTheDocument();
    expect(screen.getByText("Chambre 102")).toBeInTheDocument();

    // Changement rapide de statut en vue Liste
    const group = screen.getByRole("group", {
      name: "Statut de la mise à blanc de Chambre 101",
    });
    fireEvent.click(within(group).getByRole("button", { name: "Réalisé" }));

    await waitFor(() => {
      expect(putUrl).toContain("/api/v1/base-vie/mises-a-blanc/1");
      expect(putBody).toEqual({ statut: "realise" });
      expect(within(group).getByRole("button", { name: "Réalisé" })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
    });

    // Bascule vers la vue Planning (grille chambres × jours)
    fireEvent.click(screen.getByRole("button", { name: "Planning" }));
    expect(screen.getByRole("button", { name: "Planning" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByRole("columnheader", { name: "Chambre" })).toBeInTheDocument();
    expect(screen.getByText("L. Martin")).toBeInTheDocument();
    expect(screen.getByText("S. Bernard")).toBeInTheDocument();
  });

  it("exécute la génération en 2 étapes (dry_run: true → dry_run: false) avec invalidation d'aperçu", async () => {
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: makeUser({ role: "admin" }),
    };

    const generateCalls: Record<string, unknown>[] = [];
    const previewResult: BaseVieGenerateResult = {
      service_id: 1,
      date_debut: "2026-12-21",
      date_fin: "2026-12-27",
      dry_run: true,
      to_create: 4,
      to_update: 1,
      to_delete: 0,
      preserved: 2,
      skipped_no_chambre: 1,
      total_targeted: 8,
    };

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
        return jsonResponse(makeGrid(), 200);
      }
      if (urlStr.includes("/api/v1/base-vie/mises-a-blanc") && method === "GET") {
        return jsonResponse(makeMisesABlanc(), 200);
      }
      if (urlStr.endsWith("/api/v1/base-vie/generate") && method === "POST") {
        const body = JSON.parse(String(init?.body ?? "{}")) as Record<string, unknown>;
        generateCalls.push(body);
        return jsonResponse({ ...previewResult, dry_run: Boolean(body.dry_run) }, 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${method} ${urlStr}` }, 500);
    });

    renderAt("/planning?period=1w&date=2026-12-21&service_id=1");

    const filtersToggle = await screen.findByRole("button", { name: /Filtres/i });
    fireEvent.click(filtersToggle);
    fireEvent.change(screen.getByLabelText("Type de planning"), {
      target: { value: "base_vie" },
    });

    const openGenBtn = await screen.findByRole("button", {
      name: "Générer les mises à blanc",
    });
    fireEvent.click(openGenBtn);

    const dialog = await screen.findByRole("dialog", { name: "Générer les mises à blanc" });
    const applyBtn = within(dialog).getByRole("button", { name: "Appliquer" });
    expect(applyBtn).toBeDisabled();

    // Étape 1 : Aperçu
    fireEvent.click(within(dialog).getByRole("button", { name: "Aperçu" }));
    expect(await within(dialog).findByLabelText("Résultat de l'aperçu")).toBeInTheDocument();
    expect(within(dialog).getByText("À créer")).toBeInTheDocument();
    expect(within(dialog).getByText("À mettre à jour")).toBeInTheDocument();
    expect(within(dialog).getByText("À supprimer")).toBeInTheDocument();
    expect(within(dialog).getByText("Préservées")).toBeInTheDocument();
    expect(within(dialog).getByText("Sans chambre")).toBeInTheDocument();
    expect(applyBtn).not.toBeDisabled();

    // Invalidation d'aperçu au changement de paramètre
    fireEvent.change(within(dialog).getByLabelText("Date fin"), {
      target: { value: "2026-12-28" },
    });
    expect(within(dialog).queryByLabelText("Résultat de l'aperçu")).not.toBeInTheDocument();
    expect(applyBtn).toBeDisabled();

    // Nouvel aperçu puis appliquer
    fireEvent.click(within(dialog).getByRole("button", { name: "Aperçu" }));
    expect(await within(dialog).findByLabelText("Résultat de l'aperçu")).toBeInTheDocument();
    fireEvent.click(applyBtn);

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      expect(screen.getByRole("status")).toHaveTextContent(/Génération terminée/i);
    });

    expect(generateCalls).toHaveLength(3);
    expect(generateCalls[0]).toMatchObject({ dry_run: true, service_id: 1 });
    expect(generateCalls[1]).toMatchObject({
      dry_run: true,
      service_id: 1,
      date_fin: "2026-12-28",
    });
    expect(generateCalls[2]).toMatchObject({
      dry_run: false,
      service_id: 1,
      date_fin: "2026-12-28",
    });
  });

  it("utilise page_size<=200 et charge les services même si agents échoue sur /admin/base-vie", async () => {
    const tokenPayload: TokenResponse = {
      access_token: "token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: makeUser({ role: "admin" }),
    };
    const requestedUrls: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const urlStr = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      requestedUrls.push(urlStr);

      if (urlStr.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      if (urlStr.includes("/api/v1/admin/services")) {
        return jsonResponse(paginate(makeServices()), 200);
      }
      if (urlStr.includes("/api/v1/admin/agents")) {
        return jsonResponse({ detail: "Erreur agents" }, 500);
      }
      if (urlStr.includes("/api/v1/admin/chambres") && method === "GET") {
        return jsonResponse(paginate(makeChambres()), 200);
      }
      return jsonResponse({ detail: `Unexpected: ${method} ${urlStr}` }, 500);
    });

    renderAt("/admin/base-vie");

    expect(await screen.findByRole("button", { name: "Nouvelle chambre" })).toBeInTheDocument();
    expect(requestedUrls.some((u) => u.includes("page_size=500"))).toBe(false);
    expect(requestedUrls.some((u) => u.includes("/admin/services?page=1&page_size=200"))).toBe(true);
    expect(requestedUrls.some((u) => u.includes("/admin/agents?page=1&page_size=200"))).toBe(true);
    expect(await screen.findByRole("alert")).toHaveTextContent(/Agents/i);

    fireEvent.click(screen.getByRole("button", { name: "Nouvelle chambre" }));
    const dialog = screen.getByRole("dialog", { name: "Nouvelle chambre" });
    const serviceSelect = within(dialog).getByLabelText(/Service/);
    expect(
      within(serviceSelect).getByRole("option", { name: "Production" }),
    ).toBeInTheDocument();
  });
});

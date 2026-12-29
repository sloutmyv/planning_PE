import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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
  TrajetHoraire,
  TransportConfig,
} from "../lib/transportApi";
import { computeTrajetPreview } from "../lib/trajetSchedule";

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

function buildTrajetFromBody(
  id: number,
  body: {
    nom: string;
    direction: "vers_centrale" | "vers_domicile";
    heure_depart?: string | null;
    arrets_ordonnes?: number[];
    arrets?: Array<{ arret_navette_id: number; ordre?: number; temps_precedent_minutes: number }>;
    horaires?: Array<{ heure_sur_site: string; heure_depart_theorique?: string | null }>;
    parent_trajet_id?: number | null;
    parent_trajet_ids?: number[] | null;
    temps_vers_service_minutes?: number;
    service_id: number;
    actif: boolean;
  },
  arrets: ArretNavette[],
  allTrajets: Trajet[],
): Trajet {
  const arretsList = body.arrets ?? (body.arrets_ordonnes ?? []).map((aid, idx) => ({
    arret_navette_id: aid,
    ordre: idx + 1,
    temps_precedent_minutes: 0,
  }));
  const parentIds =
    body.parent_trajet_ids && body.parent_trajet_ids.length > 0
      ? body.parent_trajet_ids
      : body.parent_trajet_id
        ? [body.parent_trajet_id]
        : [];
  const parentObjs = parentIds
    .map((pid) => allTrajets.find((t) => t.id === pid))
    .filter((t): t is Trajet => Boolean(t));
  const preview = computeTrajetPreview({
    direction: body.direction,
    arrets: arretsList.map((item, idx) => ({
      arret_navette_id: item.arret_navette_id,
      nom: arrets.find((a) => a.id === item.arret_navette_id)?.nom ?? `Arrêt #${item.arret_navette_id}`,
      temps_precedent_minutes: idx === 0 ? 0 : item.temps_precedent_minutes,
    })),
    temps_vers_service_minutes: body.temps_vers_service_minutes ?? 0,
    horaires: (body.horaires ?? []).map((h) => ({
      heure_sur_site: h.heure_sur_site,
      heure_depart_theorique: h.heure_depart_theorique ?? null,
    })),
    parents: parentObjs.map((parent) => ({
      direction: parent.direction,
      arrets: parent.arrets_details.map((d, idx) => ({
        arret_navette_id: d.id,
        nom: d.nom,
        temps_precedent_minutes: idx === 0 ? 0 : d.temps_precedent_minutes,
      })),
      temps_vers_service_minutes: parent.temps_vers_service_minutes,
      horaires: parent.horaires.map((h) => ({
        heure_sur_site: h.heure_sur_site,
        heure_depart_theorique: h.heure_depart_theorique,
      })),
      horaires_effectifs: parent.horaires_effectifs,
    })),
  });
  const ownHoraires: TrajetHoraire[] = preview.isInheritingParent ? [] : preview.horairesEffectifs;
  return {
    id,
    nom: body.nom,
    direction: body.direction,
    heure_depart: body.heure_depart ?? null,
    arrets_ordonnes: arretsList.map((a) => a.arret_navette_id),
    arrets_details: arretsList.map((item, idx) => {
      const a = arrets.find((x) => x.id === item.arret_navette_id)!;
      return {
        id: a.id,
        nom: a.nom,
        actif: a.actif,
        ordre: idx + 1,
        temps_precedent_minutes: idx === 0 ? 0 : item.temps_precedent_minutes,
      };
    }),
    service_id: body.service_id,
    service_nom: SERVICES.find((s) => s.id === body.service_id)?.nom ?? null,
    parent_trajet_id: parentObjs[0]?.id ?? null,
    parent_trajet_nom: parentObjs[0]?.nom ?? null,
    parent_trajet_ids: parentObjs.map((p) => p.id),
    parents: parentObjs.map((p) => ({ id: p.id, nom: p.nom, actif: p.actif })),
    enfants: [],
    temps_vers_service_minutes: body.temps_vers_service_minutes ?? 0,
    duree_totale_minutes: preview.dureeTotaleMinutes,
    horaires: ownHoraires,
    horaires_effectifs: preview.horairesEffectifs,
    actif: body.actif,
    created_at: "2026-01-02T00:00:00Z",
    updated_at: "2026-01-02T00:00:00Z",
  };
}

describe("Admin Transport — Référentiels, page_size & Trajets hiérarchiques", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("affiche le lien Transport actif dans la sidebar, utilise page_size<=200 et charge les services même si agents échoue", async () => {
    const arrets = makeInitialArrets();
    const requestedUrls: string[] = [];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      requestedUrls.push(url);

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }
      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        return jsonResponse(paginated(SERVICES, 200), 200);
      }
      if (url.startsWith("/api/v1/admin/agents") && method === "GET") {
        return jsonResponse({ detail: "Erreur temporaire agents" }, 500);
      }
      if (url.startsWith("/api/v1/admin/arrets-navette") && method === "GET") {
        return jsonResponse(paginated(arrets, 200), 200);
      }
      if (url.startsWith("/api/v1/admin/trajets") && method === "GET") {
        return jsonResponse(paginated([], 200), 200);
      }

      return jsonResponse({ detail: `Unexpected: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/transport");

    expect(await screen.findByRole("heading", { name: "Transport" })).toBeInTheDocument();

    // Alerte visible pour l'échec agents (plus de catch silencieux)
    expect(await screen.findByRole("alert")).toHaveTextContent(/Agents/i);

    // Vérifier qu'aucun appel ne demande page_size=500
    expect(requestedUrls.some((u) => u.includes("page_size=500"))).toBe(false);
    expect(requestedUrls.some((u) => u.includes("/admin/services?page=1&page_size=200"))).toBe(true);
    expect(requestedUrls.some((u) => u.includes("/admin/agents?page=1&page_size=200"))).toBe(true);

    // La liste des services dans « Nouvel arrêt navette » reste peuplée !
    await user.click(screen.getByRole("button", { name: "Nouvel arrêt" }));
    const dialog = screen.getByRole("dialog", { name: "Nouvel arrêt navette" });
    const serviceSelect = within(dialog).getByLabelText(/Service/);
    expect(
      within(serviceSelect).getByRole("option", { name: "Centrale Nouméa (NOU)" }),
    ).toBeInTheDocument();
    expect(
      within(serviceSelect).getByRole("option", { name: "Centrale Prony (PRO)" }),
    ).toBeInTheDocument();

    const sidebar = screen.getByRole("complementary", { name: "Navigation administration" });
    const transportLink = within(sidebar).getByRole("link", { name: "Transport" });
    expect(transportLink).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("tab", { name: "Arrêts navette" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Trajets" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Affectations Agents → Arrêts" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Listes de transport" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Emails & Config" })).toBeInTheDocument();
    const tabs = screen.getAllByRole("tab").map((el) => el.textContent?.trim());
    expect(tabs).toEqual([
      "Arrêts navette",
      "Trajets",
      "Affectations Agents → Arrêts",
      "Listes de transport",
      "Emails & Config",
    ]);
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
        return jsonResponse(paginated(AGENTS, 200), 200);
      }
      if (url.startsWith("/api/v1/admin/arrets-navette") && method === "GET") {
        return jsonResponse(paginated(arrets, 20), 200);
      }
      if (url.startsWith("/api/v1/admin/trajets") && method === "GET") {
        return jsonResponse(paginated([], 200), 200);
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

  it("affiche « Vers service », crée un trajet parent puis un trajet fille hérité, et bloque la suppression du parent (409)", async () => {
    const arrets = makeInitialArrets();
    const trajets: Trajet[] = [];
    const postedPayloads: unknown[] = [];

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
        return jsonResponse(paginated(AGENTS, 200), 200);
      }
      if (url.startsWith("/api/v1/admin/arrets-navette") && method === "GET") {
        return jsonResponse(paginated(arrets, 200), 200);
      }
      if (url.startsWith("/api/v1/admin/trajets") && method === "GET") {
        return jsonResponse(paginated(trajets, 20), 200);
      }
      if (url.endsWith("/api/v1/admin/trajets") && method === "POST") {
        const body = JSON.parse(String(init?.body)) as Parameters<typeof buildTrajetFromBody>[1];
        postedPayloads.push(body);
        const created = buildTrajetFromBody(50 + trajets.length, body, arrets, trajets);
        for (const pid of created.parent_trajet_ids) {
          const parent = trajets.find((t) => t.id === pid);
          if (parent) {
            parent.enfants = [
              ...parent.enfants,
              { id: created.id, nom: created.nom, actif: created.actif },
            ];
          }
        }
        trajets.push(created);
        return jsonResponse(created, 201);
      }
      if (url.endsWith("/api/v1/admin/trajets/50") && method === "DELETE") {
        return jsonResponse(
          {
            detail: "Impossible de supprimer ce trajet car il possède des trajets fille rattachés",
            code: "CONFLICT_IN_USE",
            context: {
              entity: "trajet",
              entity_id: 50,
              can_close: false,
              links: [
                {
                  type: "trajets_filles",
                  label: "Trajets fille",
                  count: 1,
                  items: [{ id: 51, label: "Navette Fille Nord" }],
                },
              ],
            },
          },
          409,
        );
      }

      return jsonResponse({ detail: `Unexpected: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/transport");

    await screen.findByText("Gare Moselle");
    await user.click(screen.getByRole("tab", { name: "Trajets" }));
    expect(await screen.findByText("Aucun trajet trouvé.")).toBeInTheDocument();

    // Vérifier libellé "Vers service" dans le filtre (et absence de "Vers centrale")
    const dirFilter = screen.getByLabelText("Filtrer les trajets par direction");
    expect(within(dirFilter).getByRole("option", { name: "Vers service" })).toBeInTheDocument();
    expect(screen.queryByText(/Vers centrale/i)).not.toBeInTheDocument();

    // 1. Création trajet parent avec 2 arrêts, temps de route, temps vers service et 2 horaires (dont 1 manuel)
    await user.click(screen.getByRole("button", { name: "Nouveau trajet" }));
    const dialog = screen.getByRole("dialog", { name: "Nouveau trajet" });

    expect(within(dialog).getByRole("option", { name: "Vers service" })).toBeInTheDocument();
    expect(within(dialog).queryByText(/Vers centrale/i)).not.toBeInTheDocument();

    await user.selectOptions(within(dialog).getByLabelText(/^Service\s*\*/), "1");
    await user.type(within(dialog).getByLabelText(/^Nom\s*\*/), "Navette Matin");

    const addSelect = within(dialog).getByLabelText("Sélectionner un arrêt à ajouter");
    expect(within(addSelect).queryByRole("option", { name: "Quai Prony" })).not.toBeInTheDocument();

    await user.selectOptions(addSelect, "1");
    await user.click(within(dialog).getByRole("button", { name: /Ajouter l'arrêt/i }));
    await user.selectOptions(addSelect, "2");
    await user.click(within(dialog).getByRole("button", { name: /Ajouter l'arrêt/i }));

    // Réordonner : Place des Cocotiers en premier, Gare Moselle en 2e
    await user.click(within(dialog).getByRole("button", { name: "Monter Place des Cocotiers" }));
    const deltaInput = within(dialog).getByLabelText("Temps depuis arrêt préc. (min)");
    await user.clear(deltaInput);
    await user.type(deltaInput, "15");

    // Absence de l'encart "dernier arrêt → Service" et "dernier arrêt → Relais parent"
    expect(
      within(dialog).queryByLabelText(/dernier arrêt → Service/i),
    ).not.toBeInTheDocument();
    expect(
      within(dialog).queryByLabelText(/dernier arrêt → Relais parent/i),
    ).not.toBeInTheDocument();

    // Absence des libellés confus ("Surcharge départ", bouton "Auto", badge "Manuel")
    expect(within(dialog).queryByText(/Surcharge départ/i)).not.toBeInTheDocument();

    // Ajouter 07:00 (auto -> 06:45) et 19:00 (départ 18:00), puis modifier 19:00 inline -> 18:05
    await user.type(within(dialog).getByLabelText("Heure d'arrivée sur site"), "07:00");
    await user.click(within(dialog).getByRole("button", { name: /Ajouter l'horaire/i }));

    await user.type(within(dialog).getByLabelText("Heure d'arrivée sur site"), "19:00");
    await user.type(within(dialog).getByLabelText("Heure de départ navette (opt.)"), "18:00");
    await user.click(within(dialog).getByRole("button", { name: /Ajouter l'horaire/i }));

    expect(within(dialog).queryByText(/Surcharge départ/i)).not.toBeInTheDocument();
    expect(within(dialog).queryByRole("button", { name: "Auto" })).not.toBeInTheDocument();
    expect(within(dialog).queryByText("Manuel")).not.toBeInTheDocument();

    // Modifier inline l'horaire 19:00 -> départ 18:05
    await user.click(within(dialog).getByRole("button", { name: "Modifier l'horaire 19:00" }));
    const editDepInput = within(dialog).getByLabelText("Heure de départ navette (opt.)", {
      selector: "#edit-horaire-depart-1",
    });
    await user.clear(editDepInput);
    await user.type(editDepInput, "18:05");
    await user.click(within(dialog).getByRole("button", { name: "Valider" }));

    // Aperçu temps réel visible sans "Service (+0m · ...)"
    expect(within(dialog).getByText(/Durée totale du tronçon : 15 min/i)).toBeInTheDocument();
    expect(within(dialog).getByText(/Départ navette 06:45/)).toBeInTheDocument();
    expect(within(dialog).getByText(/Départ navette 18:05/)).toBeInTheDocument();
    expect(within(dialog).getByText(/Gare Moselle \(\+15m · 07:00\)/)).toBeInTheDocument();
    expect(within(dialog).queryByText(/Service \(\+0m/i)).not.toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    expect(await screen.findByText("Navette Matin")).toBeInTheDocument();
    expect(postedPayloads[0]).toEqual({
      service_id: 1,
      nom: "Navette Matin",
      direction: "vers_centrale",
      parent_trajet_ids: [],
      parent_trajet_id: null,
      temps_vers_service_minutes: 0,
      actif: true,
      arrets: [
        { arret_navette_id: 2, ordre: 1, temps_precedent_minutes: 0 },
        { arret_navette_id: 1, ordre: 2, temps_precedent_minutes: 15 },
      ],
      arrets_ordonnes: [2, 1],
      horaires: [
        { heure_sur_site: "07:00", heure_depart_theorique: null },
        { heure_sur_site: "19:00", heure_depart_theorique: "18:05" },
      ],
      heure_depart: null,
    });

    // Tableau : colonne Horaires affiche uniquement l'heure de départ, colonne Service le code court
    const createdParentRow = screen.getByText("Navette Matin").closest("tr")!;
    expect(within(createdParentRow).queryByText("Manuel")).not.toBeInTheDocument();
    expect(within(createdParentRow).queryByText(/Arrivée site/i)).not.toBeInTheDocument();
    expect(within(createdParentRow).getByText("06:45")).toBeInTheDocument();
    expect(within(createdParentRow).getByText("18:05")).toBeInTheDocument();
    const svcCell = within(createdParentRow).getByText("NOU");
    expect(svcCell).toHaveAttribute("title", "Centrale Nouméa");
    expect(within(createdParentRow).getByText("Place des Cocotiers (06:45)")).toBeInTheDocument();
    expect(within(createdParentRow).getByText("Gare Moselle (+15m · 07:00)")).toBeInTheDocument();
    expect(within(createdParentRow).queryByText(/Service \(\+0m/i)).not.toBeInTheDocument();

    // 1b. Création d'un 2e parent (arrive 07:05 à Gare Moselle sur 07:00) pour tester la convergence multi-parents
    await user.click(screen.getByRole("button", { name: "Nouveau trajet" }));
    const p2Dialog = screen.getByRole("dialog", { name: "Nouveau trajet" });
    await user.selectOptions(within(p2Dialog).getByLabelText(/^Service\s*\*/), "1");
    await user.type(within(p2Dialog).getByLabelText(/^Nom\s*\*/), "Navette Ouest");
    const p2AddSelect = within(p2Dialog).getByLabelText("Sélectionner un arrêt à ajouter");
    await user.selectOptions(p2AddSelect, "1");
    await user.click(within(p2Dialog).getByRole("button", { name: /Ajouter l'arrêt/i }));
    await user.type(within(p2Dialog).getByLabelText("Heure d'arrivée sur site"), "07:00");
    await user.type(within(p2Dialog).getByLabelText("Heure de départ navette (opt.)"), "07:05");
    await user.click(within(p2Dialog).getByRole("button", { name: /Ajouter l'horaire/i }));
    await user.click(within(p2Dialog).getByRole("button", { name: "Créer" }));
    expect(await screen.findByText("Navette Ouest")).toBeInTheDocument();

    // 2. Création trajet fille rattaché aux 2 parents (chronologie Relais -> Enfant, pas de → Relais final)
    await user.click(screen.getByRole("button", { name: "Nouveau trajet" }));
    const childDialog = screen.getByRole("dialog", { name: "Nouveau trajet" });
    await user.selectOptions(within(childDialog).getByLabelText(/^Service\s*\*/), "1");
    await user.type(within(childDialog).getByLabelText(/^Nom\s*\*/), "Navette Fille Nord");
    await user.click(within(childDialog).getByLabelText("Navette Matin"));
    await user.click(within(childDialog).getByLabelText("Navette Ouest"));

    // Absence de l'encart "dernier arrêt → Relais parent" en vers_centrale
    expect(
      within(childDialog).queryByLabelText(/dernier arrêt → Relais parent/i),
    ).not.toBeInTheDocument();

    const childAddSelect = within(childDialog).getByLabelText("Sélectionner un arrêt à ajouter");
    await user.selectOptions(childAddSelect, "1");
    await user.click(within(childDialog).getByRole("button", { name: /Ajouter l'arrêt/i }));
    await user.selectOptions(childAddSelect, "2");
    await user.click(within(childDialog).getByRole("button", { name: /Ajouter l'arrêt/i }));
    const childDeltaInput = within(childDialog).getByLabelText("Temps depuis arrêt préc. (min)");
    await user.clear(childDeltaInput);
    await user.type(childDeltaInput, "10");

    // Message d'héritage multi-parents et aperçu calé sur l'arrivée la plus tardive (07:05)
    expect(within(childDialog).getByText(/hérités automatiquement/i)).toBeInTheDocument();
    expect(within(childDialog).getAllByText("Hérité").length).toBeGreaterThanOrEqual(1);
    expect(within(childDialog).getByText(/Départ navette 07:05/)).toBeInTheDocument();
    expect(
      within(childDialog).getByText(/Gare Moselle \(Relais · 07:05\) → Place des Cocotiers \(\+10m · 07:15\)/),
    ).toBeInTheDocument();
    expect(within(childDialog).queryByText(/→ Relais/i)).not.toBeInTheDocument();

    await user.click(within(childDialog).getByRole("button", { name: "Créer" }));
    const childRow = (await screen.findByText("Navette Fille Nord")).closest("tr")!;
    expect(within(childRow).getByText(/Fille de Navette Matin \+ Navette Ouest/i)).toBeInTheDocument();
    expect(within(childRow).getByText("Gare Moselle (Relais · 07:05)")).toBeInTheDocument();
    expect(within(childRow).getByText("Place des Cocotiers (+10m · 07:15)")).toBeInTheDocument();
    expect(within(childRow).queryByText(/Relais \(\+0m/i)).not.toBeInTheDocument();
    expect(screen.getAllByText(/Parent · 1 fille/i)).toHaveLength(2);

    // 3. Suppression du parent bloquée par 409 CONFLICT_IN_USE
    const parentRow = screen.getByText("Navette Matin").closest("tr");
    expect(parentRow).not.toBeNull();
    await user.click(within(parentRow!).getByRole("button", { name: "Supprimer" }));
    const confirmDialog = screen.getByRole("dialog", { name: "Supprimer le trajet" });
    await user.click(within(confirmDialog).getByRole("button", { name: "Supprimer" }));

    expect(await within(confirmDialog).findByText(/Trajets fille \(1\)/i)).toBeInTheDocument();
    expect(within(confirmDialog).getByText("Navette Fille Nord")).toBeInTheDocument();
    await user.click(within(confirmDialog).getByRole("button", { name: "Annuler" }));

    // 4. Vérification du mode "Vers domicile" parent : plus d'encart Service → 1er arrêt
    await user.click(screen.getByRole("button", { name: "Nouveau trajet" }));
    const retDialog = screen.getByRole("dialog", { name: "Nouveau trajet" });
    await user.selectOptions(within(retDialog).getByLabelText(/^Service\s*\*/), "1");
    await user.type(within(retDialog).getByLabelText(/^Nom\s*\*/), "Navette Soir");
    await user.selectOptions(within(retDialog).getByLabelText(/^Direction\s*\*/), "vers_domicile");

    expect(
      within(retDialog).queryByLabelText(/Temps de trajet : Service → 1er arrêt/i),
    ).not.toBeInTheDocument();

    const retAddSelect = within(retDialog).getByLabelText("Sélectionner un arrêt à ajouter");
    await user.selectOptions(retAddSelect, "1");
    await user.click(within(retDialog).getByRole("button", { name: /Ajouter l'arrêt/i }));
    await user.selectOptions(retAddSelect, "2");
    await user.click(within(retDialog).getByRole("button", { name: /Ajouter l'arrêt/i }));
    const retDeltaInput = within(retDialog).getByLabelText("Temps depuis arrêt préc. (min)");
    await user.clear(retDeltaInput);
    await user.type(retDeltaInput, "15");

    await user.type(within(retDialog).getByLabelText("Heure de départ du site"), "19:00");
    await user.click(within(retDialog).getByRole("button", { name: /Ajouter l'horaire/i }));

    expect(
      within(retDialog).getByText(/Gare Moselle \(19:00\) → Place des Cocotiers \(\+15m · 19:15\)/),
    ).toBeInTheDocument();

    await user.click(within(retDialog).getByRole("button", { name: "Créer" }));
    const retourRow = (await screen.findByText("Navette Soir")).closest("tr")!;
    expect(within(retourRow).queryByText(/Départ site/i)).not.toBeInTheDocument();
    expect(within(retourRow).getByText("19:00")).toBeInTheDocument();
    expect(within(retourRow).getByText("Gare Moselle (19:00)")).toBeInTheDocument();
    expect(within(retourRow).getByText("Place des Cocotiers (+15m · 19:15)")).toBeInTheDocument();
    expect(within(retourRow).getByText("NOU")).toHaveAttribute("title", "Centrale Nouméa");
  });

  it("regroupe les périodes d'arrêt par agent, enchaîne avec close_previous, édite inline et supprime", async () => {
    const arrets = makeInitialArrets();
    const affectations: AffectationAgentArret[] = [];
    const postPayloads: Array<Record<string, unknown>> = [];
    let putPayload: Record<string, unknown> | null = null;
    let deletedId: number | null = null;
    let attempt = 0;
    let nextId = 77;
    const today = new Date().toISOString().slice(0, 10);

    const computeStatus = (debut: string, fin: string | null) => {
      if (fin && fin < today) return { status: "past" as const, active: false };
      if (debut > today) return { status: "upcoming" as const, active: false };
      return { status: "active" as const, active: true };
    };

    const minusOneDay = (iso: string) => {
      const [y, m, d] = iso.split("-").map(Number);
      return new Date(Date.UTC(y, m - 1, d - 1)).toISOString().slice(0, 10);
    };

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
        return jsonResponse(paginated(AGENTS, 200), 200);
      }
      if (url.startsWith("/api/v1/admin/arrets-navette") && method === "GET") {
        return jsonResponse(paginated(arrets, 200), 200);
      }
      if (url.startsWith("/api/v1/admin/trajets") && method === "GET") {
        return jsonResponse(paginated([], 200), 200);
      }
      if (url.startsWith("/api/v1/admin/affectations/agent-arret") && method === "GET") {
        return jsonResponse(paginated(affectations, 200), 200);
      }
      if (url.endsWith("/api/v1/admin/affectations/agent-arret") && method === "POST") {
        attempt += 1;
        if (attempt === 1) {
          return jsonResponse(
            {
              detail:
                "Jean Dupont est déjà affecté à l'arrêt « Gare Moselle » à partir du 01/01/2025",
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
          close_previous?: boolean;
        };
        postPayloads.push(body);
        if (body.close_previous) {
          const prevOpen = affectations.find(
            (a) =>
              a.user_id === body.user_id &&
              a.date_fin === null &&
              a.date_debut < body.date_debut,
          );
          if (prevOpen) {
            prevOpen.date_fin = minusOneDay(body.date_debut);
            const prevSt = computeStatus(prevOpen.date_debut, prevOpen.date_fin);
            prevOpen.status = prevSt.status;
            prevOpen.active = prevSt.active;
          }
        }
        const st = computeStatus(body.date_debut, body.date_fin);
        const created: AffectationAgentArret = {
          id: nextId++,
          user_id: body.user_id,
          arret_navette_id: body.arret_navette_id,
          date_debut: body.date_debut,
          date_fin: body.date_fin,
          user_matricule: "AG010",
          user_nom: "Dupont",
          user_prenom: "Jean",
          arret_navette_nom:
            arrets.find((a) => a.id === body.arret_navette_id)?.nom ?? "Arrêt",
          service_id: 1,
          service_nom: "Centrale Nouméa",
          status: st.status,
          active: st.active,
          created_at: "2026-01-02T00:00:00Z",
          updated_at: "2026-01-02T00:00:00Z",
        };
        affectations.push(created);
        return jsonResponse(created, 201);
      }
      if (url.match(/\/api\/v1\/admin\/affectations\/agent-arret\/\d+$/) && method === "PUT") {
        const id = Number(url.split("/").pop());
        const body = JSON.parse(String(init?.body)) as {
          arret_navette_id: number;
          date_debut: string;
          date_fin: string | null;
        };
        putPayload = body;
        const target = affectations.find((a) => a.id === id)!;
        target.arret_navette_id = body.arret_navette_id;
        target.arret_navette_nom =
          arrets.find((a) => a.id === body.arret_navette_id)?.nom ?? target.arret_navette_nom;
        target.date_debut = body.date_debut;
        target.date_fin = body.date_fin;
        const st = computeStatus(target.date_debut, target.date_fin);
        target.status = st.status;
        target.active = st.active;
        return jsonResponse(target, 200);
      }
      if (url.match(/\/api\/v1\/admin\/affectations\/agent-arret\/\d+$/) && method === "DELETE") {
        deletedId = Number(url.split("/").pop());
        const idx = affectations.findIndex((a) => a.id === deletedId);
        if (idx >= 0) affectations.splice(idx, 1);
        return new Response(null, { status: 204 });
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

    // 1. Modale : rejet 409 détaillé puis création initiale (2025-01-01, ouverte)
    await user.click(screen.getByRole("button", { name: "Nouvelle affectation" }));
    const dialog = screen.getByRole("dialog", { name: "Nouvelle affectation agent → arrêt" });

    const agentSelect = within(dialog).getByLabelText(/Agent/);
    expect(within(agentSelect).queryByText(/POSTE_VACANT/)).not.toBeInTheDocument();

    await user.selectOptions(within(dialog).getByLabelText(/Service/), "1");
    await user.selectOptions(within(dialog).getByLabelText(/Arrêt navette/), "1");
    await user.selectOptions(agentSelect, "10");
    fireEvent.change(within(dialog).getByLabelText(/Date début/), {
      target: { value: "2025-01-01" },
    });

    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    expect(
      await within(dialog).findByText(
        "Jean Dupont est déjà affecté à l'arrêt « Gare Moselle » à partir du 01/01/2025",
      ),
    ).toBeInTheDocument();

    await user.click(within(dialog).getByRole("button", { name: "Créer" }));
    expect(await screen.findByText("Jean Dupont")).toBeInTheDocument();

    // 2. La ligne de l'agent est dépliée automatiquement ; ajout d'une 2e période enchaînée au 01/01/2026
    const inlineArret = await screen.findByLabelText("Arrêt navette", {
      selector: "#inline-add-arret-10",
    });
    await user.selectOptions(inlineArret, "2");
    fireEvent.change(
      screen.getByLabelText("Date début", { selector: "#inline-add-debut-10" }),
      { target: { value: "2026-01-01" } },
    );

    const closePrevCheckbox = screen.getByLabelText(
      /Clôturer automatiquement « Gare Moselle » .* au 31\/12\/2025/i,
    );
    expect(closePrevCheckbox).toBeChecked();

    await user.click(screen.getByRole("button", { name: "Ajouter" }));

    await waitFor(() => {
      expect(postPayloads).toHaveLength(2);
    });
    expect(postPayloads[1]).toEqual({
      user_id: 10,
      arret_navette_id: 2,
      date_debut: "2026-01-01",
      date_fin: null,
      close_previous: true,
    });

    // Regroupement : 1 seule ligne principale pour Jean Dupont + section Historique pour la période 2025
    expect(screen.getAllByText("Jean Dupont")).toHaveLength(1);
    expect(await screen.findByText("Historique", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText(/Du 01\/01\/2025 au 31\/12\/2025/)).toBeInTheDocument();
    expect(screen.getAllByText(/Depuis le 01\/01\/2026/).length).toBeGreaterThanOrEqual(1);

    // 3. Édition inline de la période active (id=78)
    await user.click(
      screen.getByRole("button", {
        name: "Modifier la période Place des Cocotiers (01/01/2026)",
      }),
    );
    const editArretSelect = screen.getByLabelText("Arrêt navette", {
      selector: "#edit-aff-arret-78",
    });
    await user.selectOptions(editArretSelect, "1");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => {
      expect(putPayload).toEqual({
        arret_navette_id: 1,
        date_debut: "2026-01-01",
        date_fin: null,
      });
    });

    // 4. Suppression de la période active via ConfirmDialog
    await user.click(
      screen.getByRole("button", {
        name: "Supprimer la période Gare Moselle (01/01/2026)",
      }),
    );
    const confirmDialog = screen.getByRole("dialog", { name: "Supprimer l'affectation" });
    await user.click(within(confirmDialog).getByRole("button", { name: "Supprimer" }));

    await waitFor(() => {
      expect(deletedId).toBe(78);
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
        return jsonResponse(paginated(AGENTS, 200), 200);
      }
      if (url.startsWith("/api/v1/admin/arrets-navette") && method === "GET") {
        return jsonResponse(paginated(makeInitialArrets(), 200), 200);
      }
      if (url.startsWith("/api/v1/admin/trajets") && method === "GET") {
        return jsonResponse(paginated([], 200), 200);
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

  it("affiche l'onglet Listes de transport (passé/à venir, sans arrêts vides), lance la régénération immédiate et enregistre la planification auto", async () => {
    let bypassCalled = false;
    let savedScheduleBody: Record<string, unknown> | null = null;
    const configs = [
      {
        id: 1,
        service_id: 1,
        service_code: "NOU",
        service_nom: "Centrale Nouméa",
        service_fuseau_horaire: "Pacific/Noumea",
        email_transporteur: "bus@nc.nc",
        email_interne: "ops@nc.nc",
        actif: true,
        auto_generate_enabled: true,
        auto_generate_frequency: "daily",
        auto_generate_time: "00:00:00",
        auto_generate_weekday: 0,
        horizon_mois: 2,
        purge_previous_months: true,
        last_auto_generated_at: null,
        last_auto_generate_summary: null,
        next_auto_generate_at: "2026-12-29T13:00:00Z",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    const dailyDays = [
      {
        date: "2026-12-20",
        temporal_status: "past",
        total_passagers: 1,
        creneaux: [
          {
            type: "aller",
            direction: "vers_centrale",
            heure_sur_site: "07:00:00",
            is_past: true,
            total_passagers: 1,
            trajets: [
              {
                trajet_id: 10,
                trajet_nom: "NOUMEA-KOUTIO",
                direction: "vers_centrale",
                heure_depart: "05:00:00",
                is_child: false,
                parent_trajet_ids: [],
                correspondance_count: 0,
                correspondance_sources: [],
                total_passagers: 1,
                arrets: [
                  {
                    arret_navette_id: 1,
                    arret_nom: "Gare Moselle",
                    ordre: 1,
                    heure_passage: "05:00:00",
                    passagers: [
                      {
                        transport_id: 701,
                        user_id: 1,
                        matricule: "E1001",
                        nom: "Dupont",
                        prenom: "Jean",
                        equipe_nom: "Équipe A",
                        statut: "planifie",
                        heure_estimee: "05:00:00",
                        is_manual: false,
                        commentaire: null,
                      },
                    ],
                  },
                  {
                    arret_navette_id: 2,
                    arret_nom: "Arrêt Vide",
                    ordre: 2,
                    heure_passage: "05:15:00",
                    passagers: [],
                  },
                ],
              },
            ],
          },
        ],
      },
      {
        date: "2026-12-30",
        temporal_status: "future",
        total_passagers: 1,
        creneaux: [
          {
            type: "retour",
            direction: "vers_domicile",
            heure_sur_site: "16:15:00",
            is_past: false,
            total_passagers: 1,
            trajets: [
              {
                trajet_id: null,
                trajet_nom: "Navette manuelle",
                direction: "vers_domicile",
                heure_depart: "16:30:00",
                is_child: false,
                parent_trajet_ids: [],
                correspondance_count: 0,
                correspondance_sources: [],
                total_passagers: 1,
                arrets: [
                  {
                    arret_navette_id: 1,
                    arret_nom: "Gare Moselle",
                    ordre: 1,
                    heure_passage: "16:30:00",
                    passagers: [
                      {
                        transport_id: 702,
                        user_id: 1,
                        matricule: "E1001",
                        nom: "Dupont",
                        prenom: "Jean",
                        equipe_nom: "Équipe A",
                        statut: "confirme",
                        heure_estimee: "16:30:00",
                        is_manual: true,
                        commentaire: "Spécial",
                      },
                    ],
                  },
                ],
              },
            ],
          },
        ],
      },
    ];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      if (url.endsWith("/api/v1/auth/refresh")) return jsonResponse(makeTokenResponse(), 200);
      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        return jsonResponse(paginated(SERVICES.slice(0, 1), 200), 200);
      }
      if (url.startsWith("/api/v1/admin/agents") && method === "GET") {
        return jsonResponse(paginated(AGENTS, 200), 200);
      }
      if (url.startsWith("/api/v1/admin/arrets-navette") && method === "GET") {
        return jsonResponse(paginated(makeInitialArrets(), 200), 200);
      }
      if (url.startsWith("/api/v1/admin/trajets") && method === "GET") {
        return jsonResponse(paginated([], 200), 200);
      }
      if (url.endsWith("/api/v1/admin/transport/config") && method === "GET") {
        return jsonResponse(configs, 200);
      }
      if (url.includes("/api/v1/transport/daily-lists") && method === "GET") {
        return jsonResponse(dailyDays, 200);
      }
      if (url.endsWith("/api/v1/admin/transport/auto-generate/run") && method === "POST") {
        bypassCalled = true;
        return jsonResponse(
          {
            results: [
              {
                service_id: 1,
                service_nom: "Centrale Nouméa",
                date_debut: "2026-12-28",
                date_fin: "2027-01-31",
                purged_old: 3,
                to_create: 12,
                to_update: 1,
                to_delete: 0,
                preserved: 1,
                skipped_no_arret: 0,
                skipped_no_trajet: 0,
                unmatched_samples: [],
                total_targeted: 14,
                last_auto_generated_at: "2026-12-28T23:55:00Z",
                summary: "+12 créés · 3 purgés (M-1)",
              },
            ],
          },
          200,
        );
      }
      if (url.endsWith("/api/v1/admin/transport/config/1") && method === "PUT") {
        savedScheduleBody = JSON.parse(String(init?.body)) as Record<string, unknown>;
        configs[0] = {
          ...configs[0],
          ...savedScheduleBody,
          updated_at: "2026-12-28T23:56:00Z",
        };
        return jsonResponse(configs[0], 200);
      }
      return jsonResponse({ detail: `Unexpected: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/transport");

    await screen.findByText("Gare Moselle");
    await user.click(screen.getByRole("tab", { name: "Listes de transport" }));

    // Jours pliés par défaut
    const pastBanner = await screen.findByRole("button", { name: /20 décembre 2026/i });
    const futureBanner = screen.getByRole("button", { name: /30 décembre 2026/i });
    expect(pastBanner).toHaveAttribute("aria-expanded", "false");
    expect(futureBanner).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("NOUMEA-KOUTIO")).not.toBeInTheDocument();
    expect(screen.queryByText("Navette manuelle")).not.toBeInTheDocument();
    expect(screen.getAllByText("Passé").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("À venir").length).toBeGreaterThanOrEqual(1);

    // Déplier tout
    await user.click(screen.getByRole("button", { name: "Tout déplier" }));
    expect(pastBanner).toHaveAttribute("aria-expanded", "true");
    expect(futureBanner).toHaveAttribute("aria-expanded", "true");
    expect(await screen.findByText("NOUMEA-KOUTIO")).toBeInTheDocument();
    expect(screen.getByText("Navette manuelle")).toBeInTheDocument();
    expect(screen.queryByText("Arrêt Vide")).not.toBeInTheDocument();
    expect(screen.getByText("Manuel")).toBeInTheDocument();

    // Replier tout
    await user.click(screen.getByRole("button", { name: "Tout plier" }));
    expect(pastBanner).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("NOUMEA-KOUTIO")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Régénérer maintenant (M et M+1)" }));
    expect(await screen.findByText("Régénération immédiate terminée")).toBeInTheDocument();
    expect(bypassCalled).toBe(true);

    await user.click(screen.getByRole("tab", { name: "Règles de génération" }));
    expect(
      await screen.findByText("Règles métier de génération des navettes"),
    ).toBeInTheDocument();

    const card = await screen.findByRole("region", {
      name: "Planification Centrale Nouméa",
    });
    await user.selectOptions(within(card).getByLabelText("Fréquence"), "every_12h");
    await user.click(within(card).getByRole("button", { name: "Enregistrer la planification" }));

    expect(await within(card).findByText("Planification enregistrée.")).toBeInTheDocument();
    expect(savedScheduleBody).toEqual({
      auto_generate_enabled: true,
      auto_generate_frequency: "every_12h",
      auto_generate_time: "00:00:00",
      auto_generate_weekday: 0,
      horizon_mois: 2,
      purge_previous_months: true,
    });
  });
});

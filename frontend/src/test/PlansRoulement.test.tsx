import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type {
  PaginatedResponse,
  PlanJournalier,
  PlanRoulement,
  Site,
} from "../lib/adminApi";
import type { AuthUser, TokenResponse } from "../lib/api";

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
    manager: true,
    cadre: true,
    acces_planning: "ecriture_globale",
    equipe_id: null,
    departement_id: null,
    site_id: 1,
    eligible_derogation_60h: false,
    quotite: 100,
    contrat_heures: 2100,
    is_cadre_astreinte: false,
    is_chef_centrale: false,
    is_delegataire_chef: false,
    is_top5: false,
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

function renderWithRouter(initialEntry: string) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("Planning PE — CRUD Plans roulement (Bloc 2.5)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("charge les plans journaliers éligibles, édite la séquence sur 2 semaines, met à jour l'aperçu et soumet le payload structuré", async () => {
    const sites: Site[] = [
      {
        id: 1,
        code: "NOU",
        nom: "Centrale Nouméa",
        fuseau_horaire: "Pacific/Noumea",
        adresse: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    const eligiblePlans: PlanJournalier[] = [
      {
        id: 10,
        nom: "Quart Jour 12h",
        description: null,
        type_horaire_id: 100,
        type_horaire_code: "QJ",
        type_horaire_nom: "Quart de jour",
        type_horaire_couleur: "#3B82F6",
        type_horaire_utilisable_dans_roulement: true,
        heure_debut: "07:00:00",
        heure_fin: "19:00:00",
        site_id: 1,
        site_nom: "Centrale Nouméa",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    const createdRoulement: PlanRoulement = {
      id: 50,
      nom: "Cycle 2 semaines",
      description: "Roulement test",
      type: "quart",
      temps_pause: 30,
      duree_semaines: 2,
      sequence: [
        {
          semaine: 1,
          jours: [
            { jour: 1, plan_journalier_id: 10 },
            { jour: 2, plan_journalier_id: null },
            { jour: 3, plan_journalier_id: null },
            { jour: 4, plan_journalier_id: null },
            { jour: 5, plan_journalier_id: null },
            { jour: 6, plan_journalier_id: null },
            { jour: 7, plan_journalier_id: null },
          ],
        },
        {
          semaine: 2,
          jours: [
            { jour: 1, plan_journalier_id: null },
            { jour: 2, plan_journalier_id: 10 },
            { jour: 3, plan_journalier_id: null },
            { jour: 4, plan_journalier_id: null },
            { jour: 5, plan_journalier_id: null },
            { jour: 6, plan_journalier_id: null },
            { jour: 7, plan_journalier_id: null },
          ],
        },
      ],
      site_id: 1,
      site_nom: "Centrale Nouméa",
      created_at: "2026-01-02T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
    };

    let roulementListCalls = 0;

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/sites") && method === "GET") {
        const response: PaginatedResponse<Site> = {
          items: sites,
          total: sites.length,
          page: 1,
          page_size: 200,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.startsWith("/api/v1/admin/plans-journalier") && method === "GET") {
        const response: PaginatedResponse<PlanJournalier> = {
          items: eligiblePlans,
          total: eligiblePlans.length,
          page: 1,
          page_size: 200,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.startsWith("/api/v1/admin/plans-roulement") && method === "GET") {
        roulementListCalls += 1;
        const items = roulementListCalls === 1 ? [] : [createdRoulement];
        const response: PaginatedResponse<PlanRoulement> = {
          items,
          total: items.length,
          page: 1,
          page_size: 20,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.endsWith("/api/v1/admin/plans-roulement") && method === "POST") {
        return jsonResponse(createdRoulement, 201);
      }

      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/plans-roulement");

    expect(await screen.findByRole("heading", { name: "Plans roulement" })).toBeInTheDocument();
    expect(await screen.findByText("Aucun plan roulement trouvé.")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByRole("option", { name: /Centrale Nouméa \(NOU\)/i })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /Nouveau plan roulement/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouveau plan roulement/i });

    await user.type(within(dialog).getByLabelText(/^Nom/i), "Cycle 2 semaines");
    await user.selectOptions(within(dialog).getByLabelText(/^Site/i), "1");
    await user.selectOptions(within(dialog).getByLabelText(/^Type/i), "quart");
    fireEvent.change(within(dialog).getByLabelText(/Temps de pause/i), {
      target: { value: "30" },
    });
    await user.type(within(dialog).getByLabelText(/Description/i), "Roulement test");

    // Vérifier que listPlansJournalier est appelé avec utilisable_dans_roulement=true et site_id=1
    await waitFor(() => {
      const calledUrls = fetchMock.mock.calls.map(([input]) =>
        typeof input === "string" ? input : input.toString(),
      );
      expect(
        calledUrls.some(
          (url) =>
            url.startsWith("/api/v1/admin/plans-journalier?") &&
            url.includes("site_id=1") &&
            url.includes("utilisable_dans_roulement=true"),
        ),
      ).toBe(true);
    });

    // Passer la durée à 2 semaines
    fireEvent.change(within(dialog).getByLabelText(/Durée \(semaines\)/i), {
      target: { value: "2" },
    });

    const s1Lundi = await within(dialog).findByLabelText("Semaine 1 - Lundi");
    const s2Mardi = await within(dialog).findByLabelText("Semaine 2 - Mardi");

    await waitFor(() => {
      expect(
        within(s1Lundi).getByRole("option", { name: /Quart Jour 12h \(QJ 07:00–19:00\)/i }),
      ).toBeInTheDocument();
    });

    await user.selectOptions(s1Lundi, "10");
    await user.selectOptions(s2Mardi, "10");

    // Vérifier la mise à jour de l'aperçu calendrier type
    const previewHeading = within(dialog).getByRole("heading", { name: "Aperçu calendrier type" });
    const previewSection = previewHeading.closest("section");
    expect(previewSection).not.toBeNull();
    expect(within(previewSection as HTMLElement).getAllByText("QJ")).toHaveLength(2);
    expect(within(previewSection as HTMLElement).getAllByText("07:00–19:00")).toHaveLength(2);

    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Cycle 2 semaines")).toBeInTheDocument();
    expect(screen.getByText("2 sem.")).toBeInTheDocument();
    expect(screen.getByText("30 min")).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/plans-roulement",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            nom: "Cycle 2 semaines",
            description: "Roulement test",
            type: "quart",
            temps_pause: 30,
            duree_semaines: 2,
            sequence: createdRoulement.sequence,
            site_id: 1,
          }),
        }),
      );
      expect(roulementListCalls).toBe(2);
    });
  });
});

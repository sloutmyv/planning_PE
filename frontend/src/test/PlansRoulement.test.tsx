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
  Service,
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

function renderWithRouter(initialEntry: string) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("Planning — CRUD Plans roulement multi-semaines et multi-créneaux", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("retire le champ/filtre/colonne Type, supporte plusieurs roulements journaliers sur un même jour et met à jour l'aperçu", async () => {
    const services: Service[] = [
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
        service_id: 1,
        service_code: "NOU",
        service_nom: "Centrale Nouméa",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
      {
        id: 11,
        nom: "Quart Nuit 12h",
        description: null,
        type_horaire_id: 101,
        type_horaire_code: "QN",
        type_horaire_nom: "Quart de nuit",
        type_horaire_couleur: "#1E293B",
        type_horaire_utilisable_dans_roulement: true,
        heure_debut: "19:00:00",
        heure_fin: "07:00:00",
        service_id: 1,
        service_code: "NOU",
        service_nom: "Centrale Nouméa",
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    const expectedSequence = [
      {
        semaine: 1,
        jours: [
          { jour: 1, plan_journalier_ids: [10, 11] },
          { jour: 2, plan_journalier_ids: [] },
          { jour: 3, plan_journalier_ids: [] },
          { jour: 4, plan_journalier_ids: [] },
          { jour: 5, plan_journalier_ids: [] },
          { jour: 6, plan_journalier_ids: [] },
          { jour: 7, plan_journalier_ids: [] },
        ],
      },
      {
        semaine: 2,
        jours: [
          { jour: 1, plan_journalier_ids: [] },
          { jour: 2, plan_journalier_ids: [10] },
          { jour: 3, plan_journalier_ids: [] },
          { jour: 4, plan_journalier_ids: [] },
          { jour: 5, plan_journalier_ids: [] },
          { jour: 6, plan_journalier_ids: [] },
          { jour: 7, plan_journalier_ids: [] },
        ],
      },
      {
        semaine: 3,
        jours: [
          { jour: 1, plan_journalier_ids: [10, 11] },
          { jour: 2, plan_journalier_ids: [] },
          { jour: 3, plan_journalier_ids: [] },
          { jour: 4, plan_journalier_ids: [] },
          { jour: 5, plan_journalier_ids: [] },
          { jour: 6, plan_journalier_ids: [] },
          { jour: 7, plan_journalier_ids: [] },
        ],
      },
    ];

    const createdRoulement: PlanRoulement = {
      id: 50,
      nom: "Cycle 24h/24",
      description: "Roulement test",
      duree_semaines: 3,
      est_quart: true,
      sequence: expectedSequence,
      service_id: 1,
      service_nom: "Centrale Nouméa",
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

      if (url.startsWith("/api/v1/admin/services") && method === "GET") {
        const response: PaginatedResponse<Service> = {
          items: services,
          total: services.length,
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
    expect(screen.queryByLabelText("Filtrer par type")).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Type" })).not.toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Pause" })).not.toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByRole("option", { name: /Centrale Nouméa \(NOU\)/i })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /Nouveau plan roulement/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouveau plan roulement/i });
    expect(within(dialog).queryByLabelText(/^Type/i)).not.toBeInTheDocument();
    expect(within(dialog).queryByLabelText(/Temps de pause/i)).not.toBeInTheDocument();
    expect(
      within(dialog).queryByText(/utilisable en roulement sont proposés/i),
    ).not.toBeInTheDocument();

    await user.type(within(dialog).getByLabelText(/^Nom/i), "Cycle 24h/24");
    await user.selectOptions(within(dialog).getByLabelText(/^Service/i), "1");
    await user.type(within(dialog).getByLabelText(/Description/i), "Roulement test");
    await user.click(within(dialog).getByLabelText(/Plan en QUART/i));

    await waitFor(() => {
      const calledUrls = fetchMock.mock.calls.map(([input]) =>
        typeof input === "string" ? input : input.toString(),
      );
      expect(
        calledUrls.some(
          (url) =>
            url.startsWith("/api/v1/admin/plans-journalier?") &&
            url.includes("service_id=1") &&
            url.includes("utilisable_dans_roulement=true"),
        ),
      ).toBe(true);
    });

    // Ajouter une semaine -> 2 semaines
    await user.click(within(dialog).getByRole("button", { name: /Ajouter une semaine/i }));
    expect(within(dialog).getByText("Cycle de 2 semaine(s)")).toBeInTheDocument();

    const s1Lundi = await within(dialog).findByLabelText(
      "Ajouter un roulement journalier — Semaine 1 - Lundi",
    );
    const s2Mardi = await within(dialog).findByLabelText(
      "Ajouter un roulement journalier — Semaine 2 - Mardi",
    );

    await waitFor(() => {
      expect(
        within(s1Lundi).getByRole("option", { name: /Quart Jour 12h \(QJ 07:00–19:00\)/i }),
      ).toBeInTheDocument();
    });

    // Ajouter 2 créneaux (24h/24) sur S1 Lundi
    await user.selectOptions(s1Lundi, "10");
    await user.selectOptions(s1Lundi, "11");

    // Tester suppression puis ré-ajout d'un créneau
    await user.click(
      within(dialog).getByRole("button", {
        name: "Retirer Quart Nuit 12h — Semaine 1 - Lundi",
      }),
    );
    await user.selectOptions(s1Lundi, "11");

    await user.selectOptions(s2Mardi, "10");

    // Dupliquer la semaine 1 -> 3 semaines (copie [10, 11] en S3 Lundi)
    await user.click(within(dialog).getByRole("button", { name: "Dupliquer la semaine 1" }));
    expect(within(dialog).getByText("Cycle de 3 semaine(s)")).toBeInTheDocument();

    // Aperçu calendrier type mis à jour (3 cellules QJ + 2 cellules QN)
    const previewHeading = within(dialog).getByRole("heading", { name: "Aperçu calendrier type" });
    const previewSection = previewHeading.closest("section");
    expect(previewSection).not.toBeNull();
    expect(within(previewSection as HTMLElement).getAllByText("QJ")).toHaveLength(3);
    expect(within(previewSection as HTMLElement).getAllByText("QN")).toHaveLength(2);

    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Cycle 24h/24")).toBeInTheDocument();
    expect(screen.getByText("QUART")).toBeInTheDocument();
    expect(screen.getByText("3 sem.")).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/plans-roulement",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            nom: "Cycle 24h/24",
            description: "Roulement test",
            duree_semaines: 3,
            est_quart: true,
            sequence: expectedSequence,
            service_id: 1,
          }),
        }),
      );
      expect(roulementListCalls).toBe(2);
    });
  });
});

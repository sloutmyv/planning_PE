import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type {
  PaginatedResponse,
  PlanJournalier,
  ShiftType,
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

describe("Planning PE — CRUD Types horaire et Plans journalier (Bloc 2.4)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("affiche la liste des types horaire et crée un nouveau type horaire", async () => {
    const initialType: ShiftType = {
      id: 1,
      code: "QJ",
      nom: "Quart de jour",
      couleur: "#3B82F6",
      utilisable_dans_roulement: true,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    };

    const createdType: ShiftType = {
      id: 2,
      code: "QN",
      nom: "Quart de nuit",
      couleur: "#1E293B",
      utilisable_dans_roulement: true,
      created_at: "2026-01-02T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
    };

    let listCalls = 0;

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";

      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(makeTokenResponse(), 200);
      }

      if (url.startsWith("/api/v1/admin/types-horaire") && method === "GET") {
        listCalls += 1;
        const items = listCalls === 1 ? [initialType] : [initialType, createdType];
        const response: PaginatedResponse<ShiftType> = {
          items,
          total: items.length,
          page: 1,
          page_size: 20,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.endsWith("/api/v1/admin/types-horaire") && method === "POST") {
        return jsonResponse(createdType, 201);
      }

      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/types-horaire");

    expect(await screen.findByRole("heading", { name: "Types horaire" })).toBeInTheDocument();
    expect(await screen.findByText("Quart de jour")).toBeInTheDocument();
    expect(screen.getByText("#3B82F6")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Nouveau type horaire/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouveau type horaire/i });
    await user.type(within(dialog).getByLabelText(/Code/i), "QN");
    await user.type(within(dialog).getByLabelText(/Nom/i), "Quart de nuit");
    const colorInput = within(dialog).getByLabelText(/^Couleur/i);
    fireEvent.change(colorInput, { target: { value: "#1E293B" } });
    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Quart de nuit")).toBeInTheDocument();
    expect(screen.getByText("#1E293B")).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/types-horaire",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            code: "QN",
            nom: "Quart de nuit",
            couleur: "#1E293B",
            utilisable_dans_roulement: true,
          }),
        }),
      );
      expect(listCalls).toBe(2);
    });
  });

  it("ouvre la modal « Nouveau plan journalier » avec défauts 07:00/19:00, filtre les types roulement et accepte un quart de nuit 19:00 → 07:00", async () => {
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

    const shiftTypes: ShiftType[] = [
      {
        id: 10,
        code: "QN",
        nom: "Quart de nuit",
        couleur: "#1E293B",
        utilisable_dans_roulement: true,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
      {
        id: 11,
        code: "CP",
        nom: "Congé payé",
        couleur: "#F59E0B",
        utilisable_dans_roulement: false,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ];

    const createdPlan: PlanJournalier = {
      id: 100,
      nom: "Quart Nuit 12h",
      description: "Service de nuit",
      type_horaire_id: 10,
      type_horaire_code: "QN",
      type_horaire_nom: "Quart de nuit",
      type_horaire_couleur: "#1E293B",
      type_horaire_utilisable_dans_roulement: true,
      heure_debut: "19:00:00",
      heure_fin: "07:00:00",
      site_id: 1,
      site_nom: "Centrale Nouméa",
      created_at: "2026-01-02T00:00:00Z",
      updated_at: "2026-01-02T00:00:00Z",
    };

    let planListCalls = 0;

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

      if (url.startsWith("/api/v1/admin/types-horaire") && method === "GET") {
        const response: PaginatedResponse<ShiftType> = {
          items: shiftTypes,
          total: shiftTypes.length,
          page: 1,
          page_size: 200,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.startsWith("/api/v1/admin/plans-journalier") && method === "GET") {
        planListCalls += 1;
        const items = planListCalls === 1 ? [] : [createdPlan];
        const response: PaginatedResponse<PlanJournalier> = {
          items,
          total: items.length,
          page: 1,
          page_size: 20,
          pages: 1,
        };
        return jsonResponse(response, 200);
      }

      if (url.endsWith("/api/v1/admin/plans-journalier") && method === "POST") {
        return jsonResponse(createdPlan, 201);
      }

      return jsonResponse({ detail: `Unexpected URL: ${method} ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/admin/plans-journalier");

    expect(await screen.findByRole("heading", { name: "Plans journalier" })).toBeInTheDocument();
    expect(await screen.findByText("Aucun plan journalier trouvé.")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByRole("option", { name: /Centrale Nouméa \(NOU\)/i })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /Nouveau plan journalier/i }));

    const dialog = await screen.findByRole("dialog", { name: /Nouveau plan journalier/i });

    const debutInput = within(dialog).getByLabelText(/Heure début/i) as HTMLInputElement;
    const finInput = within(dialog).getByLabelText(/Heure fin/i) as HTMLInputElement;
    expect(debutInput.value).toBe("07:00");
    expect(finInput.value).toBe("19:00");

    // Avant filtrage, CP est présent dans le select
    expect(within(dialog).getByRole("option", { name: /CP — Congé payé/i })).toBeInTheDocument();

    // Cocher « Uniquement utilisables en roulement » filtre CP
    await user.click(within(dialog).getByLabelText(/Uniquement utilisables en roulement/i));
    expect(
      within(dialog).queryByRole("option", { name: /CP — Congé payé/i }),
    ).not.toBeInTheDocument();
    expect(within(dialog).getByRole("option", { name: /QN — Quart de nuit/i })).toBeInTheDocument();

    await user.type(within(dialog).getByLabelText(/^Nom/i), "Quart Nuit 12h");
    await user.selectOptions(within(dialog).getByLabelText(/^Site/i), "1");
    await user.selectOptions(within(dialog).getByLabelText(/^Type horaire/i), "10");
    fireEvent.change(debutInput, { target: { value: "19:00" } });
    fireEvent.change(finInput, { target: { value: "07:00" } });
    await user.type(within(dialog).getByLabelText(/Description/i), "Service de nuit");

    await user.click(within(dialog).getByRole("button", { name: "Créer" }));

    expect(await screen.findByText("Quart Nuit 12h")).toBeInTheDocument();
    expect(screen.getByText("19:00 – 07:00")).toBeInTheDocument();
    expect(screen.getByText("Nuit")).toBeInTheDocument();

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/plans-journalier",
        expect.objectContaining({
          method: "POST",
          credentials: "include",
          body: JSON.stringify({
            nom: "Quart Nuit 12h",
            description: "Service de nuit",
            type_horaire_id: 10,
            heure_debut: "19:00",
            heure_fin: "07:00",
            site_id: 1,
          }),
        }),
      );
      expect(planListCalls).toBe(2);
    });
  });
});

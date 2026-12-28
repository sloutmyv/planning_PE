import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type { AuthUser, TokenResponse } from "../lib/api";
import type { PlanningGrid, PlanningMeta } from "../lib/planningApi";
import type { DailyTransportDay, TransportGenerateResult } from "../lib/transportApi";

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

function makeDailyLists(): DailyTransportDay[] {
  return [
    {
      date: "2026-12-21",
      total_passagers: 1,
      creneaux: [
        {
          type: "aller",
          direction: "vers_centrale",
          heure_sur_site: "07:00:00",
          total_passagers: 1,
          trajets: [
            {
              trajet_id: 2,
              trajet_nom: "NOUMEA-KOUTIO",
              direction: "vers_centrale",
              heure_depart: "04:45:00",
              is_child: false,
              parent_trajet_ids: [],
              correspondance_count: 0,
              correspondance_sources: [],
              total_passagers: 1,
              arrets: [
                {
                  arret_navette_id: 10,
                  arret_nom: "Boulari",
                  ordre: 1,
                  heure_passage: "04:45:00",
                  passagers: [
                    {
                      transport_id: 501,
                      user_id: 1,
                      matricule: "E1001",
                      nom: "Dupont",
                      prenom: "Jean",
                      equipe_nom: "Équipe A",
                      statut: "planifie",
                      heure_estimee: "04:45:00",
                      is_manual: false,
                      commentaire: null,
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

describe("Transport intégré au Planning (case à cocher, flèches ↑/↓ et modales)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("affiche/masque les flèches ↑/↓ via la case Afficher transports et ouvre la modale d'édition au clic", async () => {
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

    const indicators = await screen.findAllByTestId("transport-indicator");
    expect(indicators).toHaveLength(2);
    expect(indicators[0]).toHaveAttribute("data-transport-type", "aller");
    expect(indicators[1]).toHaveAttribute("data-transport-type", "retour");
    expect(indicators[0].getAttribute("title")).toMatch(/Vers service/i);
    expect(indicators[1].getAttribute("title")).toMatch(/Vers domicile/i);
    expect(indicators[1].getAttribute("title")).toMatch(/22\/12/);

    // Clic sur la flèche ↑ ouvre la modale d'ajustement (pas la modale de créneau)
    fireEvent.click(indicators[0]);
    const dialog = await screen.findByRole("dialog", { name: "Navette vers service" });
    fireEvent.change(within(dialog).getByLabelText("Statut"), {
      target: { value: "confirme" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => {
      expect(putBody).toEqual({
        statut: "confirme",
        heure_estimee: "04:45",
        commentaire: null,
      });
    });
  });

  it("exécute la génération avec aperçu (skipped_no_trajet) et ouvre les listes journalières + export PDF", async () => {
    const user = makeUser({ role: "admin" });
    const generateCalls: unknown[] = [];
    const fetchedUrls: string[] = [];

    const dryResult: TransportGenerateResult = {
      service_id: 1,
      date_debut: "2026-12-21",
      date_fin: "2026-12-22",
      dry_run: true,
      to_create: 2,
      to_update: 0,
      to_delete: 0,
      preserved: 0,
      skipped_no_arret: 0,
      skipped_no_trajet: 1,
      unmatched_samples: ["21/12/2026 Retour 18:15 — Jean Dupont (Boulari)"],
      total_targeted: 3,
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const urlStr = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      fetchedUrls.push(`${method} ${urlStr}`);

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
      if (urlStr.endsWith("/api/v1/transport/generate") && method === "POST") {
        const body = JSON.parse(String(init?.body)) as { dry_run: boolean };
        generateCalls.push(body);
        return jsonResponse({ ...dryResult, dry_run: body.dry_run }, 200);
      }
      if (urlStr.includes("/api/v1/transport/daily-lists") && method === "GET") {
        return jsonResponse(makeDailyLists(), 200);
      }
      if (urlStr.includes("/api/v1/export/pdf")) {
        return new Response("%PDF-1.4", {
          status: 200,
          headers: {
            "Content-Type": "application/pdf",
            "Content-Disposition": 'attachment; filename="transport.pdf"',
          },
        });
      }
      return jsonResponse({ detail: `Unexpected: ${method} ${urlStr}` }, 500);
    });

    const originalCreateObjectURL = URL.createObjectURL;
    const originalRevokeObjectURL = URL.revokeObjectURL;
    const createObjectURLMock = vi.fn(() => "blob:test");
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
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    try {
      renderAt("/planning?period=1w&date=2026-12-21");

      fireEvent.click(await screen.findByLabelText(/Afficher transports/i));

      // Génération
      fireEvent.click(screen.getByRole("button", { name: "Générer transports" }));
      const genDialog = await screen.findByRole("dialog", { name: "Générer les transports" });
      fireEvent.click(within(genDialog).getByRole("button", { name: "Aperçu" }));
      expect(await within(genDialog).findByText(/Aperçu avant génération/i)).toBeInTheDocument();
      expect(
        within(genDialog).getByText(/21\/12\/2026 Retour 18:15 — Jean Dupont \(Boulari\)/),
      ).toBeInTheDocument();

      fireEvent.click(within(genDialog).getByRole("button", { name: "Générer" }));
      await waitFor(() => {
        expect(generateCalls).toHaveLength(2);
      });
      fireEvent.click(within(genDialog).getByRole("button", { name: "Fermer" }));

      // Listes journalières + export PDF
      fireEvent.click(screen.getByRole("button", { name: "Listes journalières" }));
      const listsDialog = await screen.findByRole("dialog", {
        name: "Listes journalières de transport",
      });
      expect(await within(listsDialog).findByText(/NOUMEA-KOUTIO/)).toBeInTheDocument();
      expect(within(listsDialog).getByText(/Jean Dupont \(Équipe A\)/)).toBeInTheDocument();

      fireEvent.click(within(listsDialog).getByRole("button", { name: /Exporter PDF \(période\)/i }));
      await waitFor(() => {
        expect(fetchedUrls.some((u) => u.includes("/api/v1/export/pdf?type=transport"))).toBe(
          true,
        );
      });
      await waitFor(() => {
        expect(revokeObjectURLMock).toHaveBeenCalledWith("blob:test");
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
    }
  });
});

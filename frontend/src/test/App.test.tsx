import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type { AdminDashboardData, AuthUser, TokenResponse } from "../lib/api";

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
    equipe_id: null,
    departement_id: null,
    service_id: 1,
    ...overrides,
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

describe("Planning PE — Administration", () => {
  it("redirige un utilisateur non authentifié de /admin vers /login", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse({ detail: "Non authentifié", code: "AUTH_REQUIRED" }, 401);
      }
      return jsonResponse({ detail: "Unexpected URL" }, 500);
    });

    renderWithRouter("/admin");

    expect(await screen.findByLabelText(/Matricule/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Mot de passe/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Connexion/i })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/auth/refresh",
      expect.objectContaining({ method: "POST", credentials: "include" }),
    );
  });

  it("connecte un admin via /login et affiche le layout admin avec les 6 compteurs et le lien parcours", async () => {
    const adminUser = makeUser({
      id: 10,
      matricule: "ADMIN1",
      nom: "Martin",
      prenom: "Claire",
      role: "admin",
    });

    const tokenPayload: TokenResponse = {
      access_token: "access-token-admin",
      token_type: "bearer",
      expires_in: 900,
      user: adminUser,
    };

    const dashboardPayload: AdminDashboardData = {
      counts: {
        services: 3,
        departements: 7,
        teams: 12,
        postes: 18,
        users: 45,
        shift_types: 9,
      },
      admin: adminUser,
    };

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse({ detail: "Non authentifié", code: "AUTH_REQUIRED" }, 401);
      }
      if (url.endsWith("/api/v1/auth/login") && init?.method === "POST") {
        return jsonResponse(tokenPayload, 200);
      }
      if (url.endsWith("/api/v1/admin/dashboard")) {
        return jsonResponse(dashboardPayload, 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
    });

    const user = userEvent.setup();
    renderWithRouter("/login");

    const matriculeInput = await screen.findByLabelText(/Matricule/i);
    const passwordInput = screen.getByLabelText(/Mot de passe/i);
    const submitButton = screen.getByRole("button", { name: /Connexion/i });

    await user.type(matriculeInput, "ADMIN1");
    await user.type(passwordInput, "Secret123!");
    await user.click(submitButton);

    expect(await screen.findByText("Planning - Admin")).toBeInTheDocument();
    expect(screen.getByText("CCORP 2026")).toBeInTheDocument();
    expect(screen.getByText("v0.1")).toBeInTheDocument();
    expect(screen.queryByText("Espace d'administration")).not.toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { name: /Tableau de bord administration/i }),
    ).toBeInTheDocument();

    expect(await screen.findByText("3")).toBeInTheDocument();
    expect(screen.getByText("7")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
    expect(screen.getByText("18")).toBeInTheDocument();
    expect(screen.getByText("45")).toBeInTheDocument();
    expect(screen.getByText("9")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Ouvrir le parcours de démarrage/i }),
    ).toHaveAttribute("href", "/admin/parcours");

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/auth/login",
        expect.objectContaining({ method: "POST", credentials: "include" }),
      );
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/admin/dashboard",
        expect.objectContaining({ credentials: "include" }),
      );
    });
  });

  it("affiche 403 Accès non autorisé pour un utilisateur non-admin sur /admin", async () => {
    const regularUser = makeUser({
      id: 42,
      matricule: "USER42",
      nom: "Bernard",
      prenom: "Luc",
      role: "agent",
      acces_planning: "lecture_seul",
    });

    const tokenPayload: TokenResponse = {
      access_token: "access-token-user",
      token_type: "bearer",
      expires_in: 900,
      user: regularUser,
    };

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) {
        return jsonResponse(tokenPayload, 200);
      }
      return jsonResponse({ detail: `Unexpected URL: ${url}` }, 500);
    });

    renderWithRouter("/admin");

    expect(await screen.findByRole("heading", { name: /Accès non autorisé/i })).toBeInTheDocument();
    expect(
      screen.queryByRole("heading", { name: /Tableau de bord administration/i }),
    ).not.toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalledWith("/api/v1/admin/dashboard", expect.anything());
  });
});

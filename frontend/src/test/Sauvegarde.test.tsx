import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../context/AuthContext";
import type { AuthUser, TokenResponse } from "../lib/api";
import type { JsonImportResponse } from "../lib/exportApi";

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

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function makeRefreshResponse(): Response {
  const token: TokenResponse = {
    access_token: "admin-access-token",
    token_type: "bearer",
    expires_in: 900,
    user: makeAdminUser(),
  };
  return jsonResponse(token, 200);
}

function renderSauvegardePage() {
  return render(
    <MemoryRouter initialEntries={["/admin/sauvegarde"]}>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </MemoryRouter>,
  );
}

function makeValidDumpFile(name = "sauvegarde.json"): File {
  const payload = {
    format_version: 1,
    exported_at: "2026-12-23T12:00:00Z",
    data: {
      services: [{ code: "PROD", nom: "Production" }],
      postes: [{ nom: "Chef de quart" }],
    },
  };
  return new File([JSON.stringify(payload)], name, { type: "application/json" });
}

function makeImportResult(dryRun: boolean, mode: "merge" | "replace" = "merge"): JsonImportResponse {
  return {
    mode,
    dry_run: dryRun,
    total_created: 2,
    total_updated: 1,
    total_skipped: 0,
    tables: {
      services: { created: 1, updated: 1, skipped: 0 },
      postes: { created: 1, updated: 0, skipped: 0 },
    },
  };
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("Admin — Exports & Sauvegarde JSON", () => {
  it("déclenche le téléchargement de l'export JSON, révoque l'URL Blob et affiche la confirmation", async () => {
    const originalCreateObjectURL = URL.createObjectURL;
    const originalRevokeObjectURL = URL.revokeObjectURL;
    const createObjectURLMock = vi.fn(() => "blob:mock-json-export");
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
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) {
        return makeRefreshResponse();
      }
      if (url.endsWith("/api/v1/export/json") && init?.method === "GET") {
        return new Response(JSON.stringify({ format_version: 1, data: {} }), {
          status: 200,
          headers: {
            "Content-Type": "application/json",
            "Content-Disposition": 'attachment; filename="planning_export_2026-12-23.json"',
          },
        });
      }
      return jsonResponse({ detail: `Unexpected ${url}` }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    try {
      renderSauvegardePage();
      expect(
        await screen.findByRole("heading", { name: /Exports & Sauvegarde/i }),
      ).toBeInTheDocument();

      const downloadButton = screen.getByRole("button", { name: /Télécharger l'export JSON/i });
      fireEvent.click(downloadButton);

      expect(
        await screen.findByText(/Export téléchargé : planning_export_2026-12-23\.json/i),
      ).toBeInTheDocument();

      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/export/json",
        expect.objectContaining({ method: "GET" }),
      );
      expect(createObjectURLMock).toHaveBeenCalledTimes(1);
      expect(clickSpy).toHaveBeenCalledTimes(1);
      await waitFor(() => {
        expect(revokeObjectURLMock).toHaveBeenCalledWith("blob:mock-json-export");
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
      clickSpy.mockRestore();
    }
  });

  it("affiche une erreur claire pour un fichier JSON invalide et laisse « Appliquer l'import » désactivé", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) {
        return makeRefreshResponse();
      }
      return jsonResponse({ detail: `Unexpected ${url}` }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    renderSauvegardePage();
    await screen.findByRole("heading", { name: /Exports & Sauvegarde/i });

    const fileInput = screen.getByLabelText(/Fichier de sauvegarde JSON/i);
    const invalidFile = new File(["{not valid json"], "corrompu.json", {
      type: "application/json",
    });
    fireEvent.change(fileInput, { target: { files: [invalidFile] } });

    expect(await screen.findByRole("alert")).toHaveTextContent(/ne contient pas un JSON valide/i);
    expect(screen.getByRole("button", { name: /Valider l'import \(dry-run\)/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Appliquer l'import/i })).toBeDisabled();
  });

  it("exécute le workflow dry-run puis import réel avec tableau des compteurs par table", async () => {
    const calledUrls: string[] = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      calledUrls.push(url);
      if (url.endsWith("/api/v1/auth/refresh")) {
        return makeRefreshResponse();
      }
      if (url.includes("/api/v1/export/json/import?mode=merge&dry_run=true")) {
        return jsonResponse(makeImportResult(true, "merge"), 200);
      }
      if (url.includes("/api/v1/export/json/import?mode=merge&dry_run=false")) {
        return jsonResponse(makeImportResult(false, "merge"), 200);
      }
      return jsonResponse({ detail: `Unexpected ${url}` }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    renderSauvegardePage();
    await screen.findByRole("heading", { name: /Exports & Sauvegarde/i });

    const fileInput = screen.getByLabelText(/Fichier de sauvegarde JSON/i);
    fireEvent.change(fileInput, { target: { files: [makeValidDumpFile()] } });

    const dryRunButton = screen.getByRole("button", { name: /Valider l'import \(dry-run\)/i });
    const applyButton = screen.getByRole("button", { name: /Appliquer l'import/i });

    await waitFor(() => {
      expect(dryRunButton).toBeEnabled();
    });
    expect(applyButton).toBeDisabled();

    fireEvent.click(dryRunButton);

    expect(await screen.findByText(/Simulation \(dry-run\)/i)).toBeInTheDocument();
    const table = screen.getByRole("table");
    expect(within(table).getByText("services")).toBeInTheDocument();
    expect(within(table).getByText("postes")).toBeInTheDocument();
    expect(within(table).getByText("Total")).toBeInTheDocument();

    expect(applyButton).toBeEnabled();

    fireEvent.click(applyButton);

    expect(await screen.findByText(/Import appliqué/i)).toBeInTheDocument();
    expect(
      calledUrls.some((url) => url.includes("/api/v1/export/json/import?mode=merge&dry_run=true")),
    ).toBe(true);
    expect(
      calledUrls.some((url) => url.includes("/api/v1/export/json/import?mode=merge&dry_run=false")),
    ).toBe(true);
  });

  it("affiche la bannière d'avertissement et invalide le dry-run lors du passage en mode remplacement", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/v1/auth/refresh")) {
        return makeRefreshResponse();
      }
      if (url.includes("/api/v1/export/json/import?mode=merge&dry_run=true")) {
        return jsonResponse(makeImportResult(true, "merge"), 200);
      }
      return jsonResponse({ detail: `Unexpected ${url}` }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    renderSauvegardePage();
    await screen.findByRole("heading", { name: /Exports & Sauvegarde/i });

    const fileInput = screen.getByLabelText(/Fichier de sauvegarde JSON/i);
    fireEvent.change(fileInput, { target: { files: [makeValidDumpFile()] } });

    const dryRunButton = screen.getByRole("button", { name: /Valider l'import \(dry-run\)/i });
    const applyButton = screen.getByRole("button", { name: /Appliquer l'import/i });

    await waitFor(() => {
      expect(dryRunButton).toBeEnabled();
    });

    fireEvent.click(dryRunButton);
    expect(await screen.findByText(/Simulation \(dry-run\)/i)).toBeInTheDocument();
    expect(applyButton).toBeEnabled();

    const replaceRadio = screen.getByRole("radio", { name: /Remplacer toute la base/i });
    fireEvent.click(replaceRadio);

    expect(
      screen.getByText(/le mode remplacement supprime les données existantes avant restauration/i),
    ).toBeInTheDocument();
    expect(applyButton).toBeDisabled();
  });
});

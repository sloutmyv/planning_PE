import { ApiError, getAccessToken, refreshSession } from "./api";
import type { ShiftTypeCategorie } from "./adminApi";

export type PdfExportType = "planning" | "transport" | "base-vie" | "suivi";

export interface DownloadPdfParams {
  type: PdfExportType;
  start_date?: string | null;
  end_date?: string | null;
  service_id?: number | null;
  departement_id?: number | null;
  equipe_id?: number | null;
  poste_id?: number | null;
  user_id?: number | null;
  user_ids?: number[] | null;
  categorie?: ShiftTypeCategorie | null;
}

const EXPORT_PDF_URL = "/api/v1/export/pdf";
const EXPORT_JSON_URL = "/api/v1/export/json";
const IMPORT_JSON_URL = "/api/v1/export/json/import";

export type JsonImportMode = "merge" | "replace";

export interface JsonImportTableCount {
  created: number;
  updated: number;
  skipped: number;
}

export interface JsonImportResponse {
  mode: JsonImportMode;
  dry_run: boolean;
  total_created: number;
  total_updated: number;
  total_skipped: number;
  tables: Record<string, JsonImportTableCount>;
}

function sanitizeFilename(raw: string, fallback: string): string {
  const cleaned = raw
    .replace(/[\x00-\x1f\x7f]/g, "")
    .replace(/[/\\]/g, "")
    .replace(/"/g, "")
    .trim();
  return cleaned || fallback;
}

function extractFilenameFromHeader(header: string | null, fallback: string): string {
  if (!header) return fallback;

  const utf8Match = /filename\*\s*=\s*UTF-8''([^;\s]+)/i.exec(header);
  if (utf8Match?.[1]) {
    try {
      const decoded = decodeURIComponent(utf8Match[1].replace(/^"|"$/g, ""));
      const sanitized = sanitizeFilename(decoded, "");
      if (sanitized) return sanitized;
    } catch {
      // Fallback to standard filename parsing below
    }
  }

  const quotedMatch = /filename\s*=\s*"([^"]+)"/i.exec(header);
  if (quotedMatch?.[1]) {
    const sanitized = sanitizeFilename(quotedMatch[1], "");
    if (sanitized) return sanitized;
  }

  const plainMatch = /filename\s*=\s*([^;\s]+)/i.exec(header);
  if (plainMatch?.[1]) {
    const sanitized = sanitizeFilename(plainMatch[1], "");
    if (sanitized) return sanitized;
  }

  return fallback;
}

async function parseExportErrorResponse(response: Response): Promise<ApiError> {
  let detail = `Erreur HTTP ${response.status}`;
  let code = "HTTP_ERROR";
  let field: string | null | undefined;
  let context: Record<string, unknown> | undefined;

  try {
    const data = (await response.json()) as {
      detail?: unknown;
      code?: unknown;
      field?: unknown;
      context?: unknown;
    };
    if (typeof data.detail === "string" && data.detail.trim().length > 0) {
      detail = data.detail;
    }
    if (typeof data.code === "string" && data.code.trim().length > 0) {
      code = data.code;
    }
    if (typeof data.field === "string" || data.field === null) {
      field = data.field;
    }
    if (data.context && typeof data.context === "object" && !Array.isArray(data.context)) {
      context = data.context as Record<string, unknown>;
    }
  } catch {
    // Fallback to default message if response body is not JSON
  }

  return new ApiError(detail, response.status, code, field, context);
}

function buildExportQuery(params: DownloadPdfParams): string {
  const searchParams = new URLSearchParams();
  searchParams.set("type", params.type);

  if (params.start_date) searchParams.set("start_date", params.start_date);
  if (params.end_date) searchParams.set("end_date", params.end_date);
  if (params.service_id != null) searchParams.set("service_id", String(params.service_id));
  if (params.departement_id != null) {
    searchParams.set("departement_id", String(params.departement_id));
  }
  if (params.equipe_id != null) searchParams.set("equipe_id", String(params.equipe_id));
  if (params.poste_id != null) searchParams.set("poste_id", String(params.poste_id));
  if (params.user_id != null) searchParams.set("user_id", String(params.user_id));
  if (params.user_ids && params.user_ids.length > 0) {
    for (const id of params.user_ids) {
      searchParams.append("user_ids", String(id));
    }
  }
  if (params.categorie) {
    searchParams.set("categorie", params.categorie);
  }

  return searchParams.toString();
}

async function fetchExportResponse(
  url: string,
  init: RequestInit = {},
  hasRetried = false,
): Promise<Response> {
  const token = getAccessToken();
  const headers = new Headers(init.headers);
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(url, {
    ...init,
    credentials: "include",
    headers,
  });

  if (response.status === 401 && !hasRetried) {
    const refreshed = await refreshSession();
    if (refreshed?.access_token) {
      return fetchExportResponse(url, init, true);
    }
  }

  return response;
}

function triggerBlobDownload(blob: Blob, filename: string): void {
  const objectUrl = URL.createObjectURL(blob);

  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  link.style.display = "none";
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);

  window.setTimeout(() => {
    URL.revokeObjectURL(objectUrl);
  }, 0);
}

export async function downloadPdfExport(params: DownloadPdfParams): Promise<string> {
  const query = buildExportQuery(params);
  const url = `${EXPORT_PDF_URL}?${query}`;

  const response = await fetchExportResponse(url, { method: "GET" });
  if (!response.ok) {
    throw await parseExportErrorResponse(response);
  }

  const fallbackFilename = `planning_${params.type}_${params.start_date ?? ""}_${params.end_date ?? ""}.pdf`;
  const filename = extractFilenameFromHeader(
    response.headers.get("Content-Disposition"),
    fallbackFilename,
  );

  const blob = await response.blob();
  triggerBlobDownload(blob, filename);

  return filename;
}

export async function downloadJsonExport(): Promise<string> {
  const response = await fetchExportResponse(EXPORT_JSON_URL, { method: "GET" });
  if (!response.ok) {
    throw await parseExportErrorResponse(response);
  }

  const fallbackFilename = `planning_export_${new Date().toISOString().slice(0, 10)}.json`;
  const filename = extractFilenameFromHeader(
    response.headers.get("Content-Disposition"),
    fallbackFilename,
  );

  const blob = await response.blob();
  triggerBlobDownload(blob, filename);

  return filename;
}

export async function importJsonDump(
  dump: unknown,
  options: { mode: JsonImportMode; dry_run: boolean },
): Promise<JsonImportResponse> {
  const searchParams = new URLSearchParams();
  searchParams.set("mode", options.mode);
  searchParams.set("dry_run", String(options.dry_run));

  const response = await fetchExportResponse(`${IMPORT_JSON_URL}?${searchParams.toString()}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(dump),
  });

  if (!response.ok) {
    throw await parseExportErrorResponse(response);
  }

  return (await response.json()) as JsonImportResponse;
}

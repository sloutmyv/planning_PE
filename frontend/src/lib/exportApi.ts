import { ApiError, getAccessToken, refreshSession } from "./api";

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
  seuil_hebdo_heures?: number | null;
}

const EXPORT_PDF_URL = "/api/v1/export/pdf";

function extractFilenameFromHeader(header: string | null, fallback: string): string {
  if (!header) return fallback;

  const utf8Match = /filename\*\s*=\s*UTF-8''([^;\s]+)/i.exec(header);
  if (utf8Match?.[1]) {
    try {
      const decoded = decodeURIComponent(utf8Match[1].replace(/^"|"$/g, ""));
      if (decoded.trim()) return decoded.trim();
    } catch {
      // Fallback to standard filename parsing below
    }
  }

  const quotedMatch = /filename\s*=\s*"([^"]+)"/i.exec(header);
  if (quotedMatch?.[1]?.trim()) {
    return quotedMatch[1].trim();
  }

  const plainMatch = /filename\s*=\s*([^;\s]+)/i.exec(header);
  if (plainMatch?.[1]?.trim()) {
    return plainMatch[1].trim();
  }

  return fallback;
}

async function parsePdfErrorResponse(response: Response): Promise<ApiError> {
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
  if (params.seuil_hebdo_heures != null) {
    searchParams.set("seuil_hebdo_heures", String(params.seuil_hebdo_heures));
  }

  return searchParams.toString();
}

async function fetchPdfResponse(url: string, hasRetried = false): Promise<Response> {
  const token = getAccessToken();
  const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};

  const response = await fetch(url, {
    method: "GET",
    credentials: "include",
    headers,
  });

  if (response.status === 401 && !hasRetried) {
    const refreshed = await refreshSession();
    if (refreshed?.access_token) {
      return fetchPdfResponse(url, true);
    }
  }

  return response;
}

export async function downloadPdfExport(params: DownloadPdfParams): Promise<string> {
  const query = buildExportQuery(params);
  const url = `${EXPORT_PDF_URL}?${query}`;

  const response = await fetchPdfResponse(url);
  if (!response.ok) {
    throw await parsePdfErrorResponse(response);
  }

  const fallbackFilename = `planning_${params.type}_${params.start_date ?? ""}_${params.end_date ?? ""}.pdf`;
  const filename = extractFilenameFromHeader(
    response.headers.get("Content-Disposition"),
    fallbackFilename,
  );

  const blob = await response.blob();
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

  return filename;
}

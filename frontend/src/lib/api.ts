export type UserRole = "admin" | "cadre" | "manager" | "agent";
export type AccesPlanning =
  | "lecture_seul"
  | "ecriture_equipe"
  | "ecriture_service"
  | "ecriture_tout";

export interface AuthUser {
  id: number;
  matricule: string;
  nom: string;
  prenom: string;
  email: string | null;
  role: UserRole;
  statut: string;
  type_agent: string;
  acces_planning: AccesPlanning;
  equipe_id: number | null;
  departement_id: number | null;
  service_id: number | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: AuthUser;
}

export interface AdminDashboardCounts {
  services: number;
  departements: number;
  teams: number;
  postes: number;
  users: number;
  shift_types: number;
}

export interface AdminDashboardData {
  counts: AdminDashboardCounts;
  admin: AuthUser;
}

export class ApiError extends Error {
  status: number;
  code: string;
  field?: string | null;
  context?: Record<string, unknown>;

  constructor(
    message: string,
    status: number,
    code = "API_ERROR",
    field?: string | null,
    context?: Record<string, unknown>,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.field = field;
    this.context = context;
  }
}

const API_PREFIX = "/api/v1";

let inMemoryAccessToken: string | null = null;
let refreshPromise: Promise<TokenResponse | null> | null = null;

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
}

function normalizePath(path: string): string {
  if (path.startsWith(API_PREFIX)) {
    return path;
  }
  const withSlash = path.startsWith("/") ? path : `/${path}`;
  return `${API_PREFIX}${withSlash}`;
}

function isAuthBypassPath(url: string): boolean {
  return (
    url.startsWith(`${API_PREFIX}/auth/login`) ||
    url.startsWith(`${API_PREFIX}/auth/refresh`) ||
    url.startsWith(`${API_PREFIX}/auth/logout`)
  );
}

async function parseErrorResponse(response: Response): Promise<ApiError> {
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

export async function refreshSession(): Promise<TokenResponse | null> {
  if (refreshPromise) {
    return refreshPromise;
  }

  refreshPromise = (async () => {
    try {
      const response = await fetch(`${API_PREFIX}/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
        },
      });

      if (!response.ok) {
        setAccessToken(null);
        return null;
      }

      const data = (await response.json()) as TokenResponse;
      setAccessToken(data.access_token);
      return data;
    } catch {
      setAccessToken(null);
      return null;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  hasRetried = false,
): Promise<T> {
  const url = normalizePath(path);
  const headers = new Headers(options.headers);

  const isFormData = typeof FormData !== "undefined" && options.body instanceof FormData;
  if (!isFormData && options.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  if (inMemoryAccessToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${inMemoryAccessToken}`);
  }

  const response = await fetch(url, {
    ...options,
    headers,
    credentials: "include",
  });

  if (response.status === 401 && !isAuthBypassPath(url) && !hasRetried) {
    const refreshed = await refreshSession();
    if (refreshed?.access_token) {
      return apiFetch<T>(path, options, true);
    }
  }

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

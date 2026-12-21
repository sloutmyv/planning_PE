import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  apiFetch,
  refreshSession,
  setAccessToken,
  type AuthUser,
  type TokenResponse,
} from "../lib/api";

interface AuthContextValue {
  user: AuthUser | null;
  accessToken: string | null;
  isLoading: boolean;
  login: (matricule: string, password: string, rememberMe?: boolean) => Promise<AuthUser>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [accessToken, setAccessTokenState] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);

  useEffect(() => {
    let active = true;

    async function bootstrapSession() {
      const refreshed = await refreshSession();
      if (!active) {
        return;
      }
      if (refreshed) {
        setAccessTokenState(refreshed.access_token);
        setUser(refreshed.user);
      } else {
        setAccessToken(null);
        setAccessTokenState(null);
        setUser(null);
      }
      setIsLoading(false);
    }

    void bootstrapSession();

    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(
    async (matricule: string, password: string, rememberMe = false): Promise<AuthUser> => {
      const data = await apiFetch<TokenResponse>("/auth/login", {
        method: "POST",
        body: JSON.stringify({
          matricule,
          password,
          remember_me: rememberMe,
        }),
      });
      setAccessToken(data.access_token);
      setAccessTokenState(data.access_token);
      setUser(data.user);
      return data.user;
    },
    [],
  );

  const logout = useCallback(async (): Promise<void> => {
    try {
      await apiFetch<void>("/auth/logout", {
        method: "POST",
      });
    } catch {
      // Ignore network/401 errors on logout and still clear client session state
    } finally {
      setAccessToken(null);
      setAccessTokenState(null);
      setUser(null);
    }
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      accessToken,
      isLoading,
      login,
      logout,
    }),
    [user, accessToken, isLoading, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return ctx;
}

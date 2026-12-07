import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import {
  ApiError,
  changePassword as apiChangePassword,
  getAuthToken,
  login as apiLogin,
  me as apiMe,
  register as apiRegister,
  setAuthToken,
} from '../api';
import type {
  AuthResponse,
  ChangePasswordPayload,
  LoginPayload,
  RegisterPayload,
  User,
  UserRole,
} from '../types';

interface AuthContextValue {
  user: User | null;
  token: string | null;
  role: UserRole | null;
  verified: boolean;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (payload: LoginPayload) => Promise<User>;
  register: (payload: RegisterPayload) => Promise<User>;
  changePassword: (payload: ChangePasswordPayload) => Promise<void>;
  logout: () => void;
  refreshMe: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

function extractAuthToken(response: AuthResponse): string {
  const raw = response.access_token || response.token || '';
  return raw.trim();
}

function normalizeUser(raw: User): User {
  const displayName =
    raw.name?.trim() ||
    raw.org_name?.trim() ||
    (raw.email ? raw.email.split('@')[0] : '') ||
    'Account';
  return {
    ...raw,
    name: displayName,
    city: raw.city ?? '',
    verified: Boolean(raw.verified),
  };
}

/** Manages authenticated user state, persisted JWT token, role, and verification status. */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => getAuthToken());
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(() => Boolean(getAuthToken()));

  const clearAuth = useCallback(() => {
    setAuthToken(null);
    setToken(null);
    setUser(null);
  }, []);

  const refreshMe = useCallback(async () => {
    const activeToken = getAuthToken();
    if (!activeToken) {
      setUser(null);
      setIsLoading(false);
      return;
    }
    try {
      const current = await apiMe();
      setUser(normalizeUser(current));
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearAuth();
      }
    } finally {
      setIsLoading(false);
    }
  }, [clearAuth]);

  useEffect(() => {
    if (!token) {
      return;
    }
    let active = true;
    apiMe()
      .then((current) => {
        if (active) {
          setUser(normalizeUser(current));
        }
      })
      .catch((err) => {
        if (active && err instanceof ApiError && err.status === 401) {
          clearAuth();
        }
      })
      .finally(() => {
        if (active) {
          setIsLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [token, clearAuth]);

  async function login(payload: LoginPayload): Promise<User> {
    const response = await apiLogin(payload);
    const nextToken = extractAuthToken(response);
    if (!nextToken || !response.user) {
      throw new ApiError(
        'Server returned an incomplete login response (missing access token).',
        'server',
        500,
      );
    }
    const normalized = normalizeUser(response.user);
    setAuthToken(nextToken);
    setToken(nextToken);
    setUser(normalized);
    setIsLoading(false);
    return normalized;
  }

  async function register(payload: RegisterPayload): Promise<User> {
    const response = await apiRegister(payload);
    const nextToken = extractAuthToken(response);
    if (!nextToken || !response.user) {
      throw new ApiError(
        'Server returned an incomplete registration response (missing access token).',
        'server',
        500,
      );
    }
    const normalized = normalizeUser(response.user);
    setAuthToken(nextToken);
    setToken(nextToken);
    setUser(normalized);
    setIsLoading(false);
    return normalized;
  }

  async function changePassword(payload: ChangePasswordPayload): Promise<void> {
    const response = await apiChangePassword(payload);
    if (response.access_token && response.access_token.trim()) {
      const nextToken = response.access_token.trim();
      setAuthToken(nextToken);
      setToken(nextToken);
    }
  }

  function logout() {
    clearAuth();
    setIsLoading(false);
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        role: user?.role ?? null,
        verified: Boolean(user?.verified),
        isAuthenticated: Boolean(user && token),
        isLoading,
        login,
        register,
        changePassword,
        logout,
        refreshMe,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

/** Hook to access authenticated user, token, role, verified flag, and login/logout helpers. */
export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider.');
  }
  return ctx;
}

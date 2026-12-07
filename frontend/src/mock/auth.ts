import { ApiError } from '../errors';
import type {
  AuthResponse,
  ChangePasswordPayload,
  ChangePasswordResponse,
  ForgotPasswordPayload,
  ForgotPasswordResponse,
  LoginPayload,
  RegisterPayload,
  ResetPasswordPayload,
  ResetPasswordResponse,
  User,
} from '../types';

const MOCK_USERS_STORAGE_KEY = 'secondlife_mock_users_v1';
const MOCK_RESETS_STORAGE_KEY = 'secondlife_mock_resets_v1';
const MOCK_TOKEN_PREFIX = 'mock-jwt-';

interface StoredMockUser {
  user: User;
  password: string;
}

const DEFAULT_DEMO_USERS: StoredMockUser[] = [
  {
    password: 'password123',
    user: {
      id: 'user-citizen-demo',
      email: 'citizen@demo.local',
      name: 'Asha Citizen',
      role: 'citizen',
      org_name: null,
      org_type: null,
      city: 'Bengaluru',
      verified: true,
      created_at: '2026-12-01T09:00:00Z',
    },
  },
  {
    password: 'password123',
    user: {
      id: 'user-partner-verified-demo',
      email: 'partner@demo.local',
      name: 'Ravi Demo',
      role: 'partner',
      org_name: 'DEMO GreenCycle Hub',
      org_type: 'recycler',
      city: 'Bengaluru',
      verified: true,
      created_at: '2026-12-01T09:05:00Z',
    },
  },
  {
    password: 'password123',
    user: {
      id: 'user-partner-pending-demo',
      email: 'pending@demo.local',
      name: 'Meera Demo',
      role: 'partner',
      org_name: 'DEMO Sahaya Community Trust',
      org_type: 'ngo',
      city: 'Bengaluru',
      verified: false,
      created_at: '2026-12-02T10:00:00Z',
    },
  },
];

let memoryMockUsers: StoredMockUser[] = [...DEFAULT_DEMO_USERS];

function loadMockUsers(): StoredMockUser[] {
  try {
    const raw = window.localStorage.getItem(MOCK_USERS_STORAGE_KEY);
    if (!raw) {
      return memoryMockUsers;
    }
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed) && parsed.length > 0) {
      return parsed as StoredMockUser[];
    }
  } catch {
    // Fall back to in-memory list
  }
  return memoryMockUsers;
}

function saveMockUsers(users: StoredMockUser[]): void {
  memoryMockUsers = users;
  try {
    window.localStorage.setItem(MOCK_USERS_STORAGE_KEY, JSON.stringify(users));
  } catch {
    // Ignore storage failures in private browsing
  }
}

function buildMockToken(user: User): string {
  return `${MOCK_TOKEN_PREFIX}${user.id}`;
}

export async function mockRegister(payload: RegisterPayload): Promise<AuthResponse> {
  const users = loadMockUsers();
  const normalizedEmail = payload.email.trim().toLowerCase();
  const duplicate = users.find((entry) => entry.user.email.toLowerCase() === normalizedEmail);
  if (duplicate) {
    throw new Error('An account with this email already exists.');
  }

  const isPartner = payload.role === 'partner';
  const newUser: User = {
    id: `user-${Date.now()}`,
    email: normalizedEmail,
    name: payload.name.trim(),
    role: payload.role,
    org_name: isPartner ? payload.org_name?.trim() || null : null,
    org_type: isPartner ? payload.org_type || 'ngo' : null,
    city: payload.city.trim(),
    verified: !isPartner,
    created_at: new Date().toISOString(),
  };

  saveMockUsers([...users, { user: newUser, password: payload.password }]);
  return { access_token: buildMockToken(newUser), token_type: 'bearer', user: newUser };
}

export async function mockLogin(payload: LoginPayload): Promise<AuthResponse> {
  const users = loadMockUsers();
  const normalizedEmail = payload.email.trim().toLowerCase();
  const found = users.find((entry) => entry.user.email.toLowerCase() === normalizedEmail);

  if (found) {
    if (found.password !== payload.password) {
      throw new ApiError('Invalid email or password.', 'unauthorized', 401);
    }
    return { access_token: buildMockToken(found.user), token_type: 'bearer', user: found.user };
  }

  throw new ApiError(
    'No mock account found for that email. Try citizen@demo.local, partner@demo.local, pending@demo.local (password123) or register a new account.',
    'unauthorized',
    401,
  );
}

export async function mockMe(token: string | null): Promise<User> {
  if (!token) {
    throw new ApiError('Authentication required.', 'unauthorized', 401);
  }
  const userId = token.startsWith(MOCK_TOKEN_PREFIX)
    ? token.slice(MOCK_TOKEN_PREFIX.length)
    : token;
  const users = loadMockUsers();
  const found = users.find((entry) => entry.user.id === userId);
  if (!found) {
    throw new ApiError('Session expired. Please log in again.', 'unauthorized', 401);
  }
  return found.user;
}

interface StoredMockReset {
  token: string;
  userId: string;
  expiresAtMs: number;
  used: boolean;
}

let memoryMockResets: StoredMockReset[] = [];

function loadMockResets(): StoredMockReset[] {
  try {
    const raw = window.localStorage.getItem(MOCK_RESETS_STORAGE_KEY);
    if (!raw) {
      return memoryMockResets;
    }
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) {
      return parsed as StoredMockReset[];
    }
  } catch {
    // Fall back to in-memory reset list
  }
  return memoryMockResets;
}

function saveMockResets(resets: StoredMockReset[]): void {
  memoryMockResets = resets;
  try {
    window.localStorage.setItem(MOCK_RESETS_STORAGE_KEY, JSON.stringify(resets));
  } catch {
    // Ignore storage errors in private browsing
  }
}

export async function mockChangePassword(
  payload: ChangePasswordPayload,
  token: string | null,
): Promise<ChangePasswordResponse> {
  const currentUser = await mockMe(token);
  const users = loadMockUsers();
  const idx = users.findIndex((entry) => entry.user.id === currentUser.id);
  if (idx < 0) {
    throw new ApiError('Session expired. Please log in again.', 'unauthorized', 401);
  }
  if (users[idx].password !== payload.current_password) {
    throw new ApiError('Current password is incorrect.', 'bad_request', 400);
  }
  if (payload.new_password.length < 8) {
    throw new ApiError('New password must be at least 8 characters long.', 'bad_request', 400);
  }
  if (payload.new_password === payload.current_password) {
    throw new ApiError(
      'New password must be different from your current password.',
      'bad_request',
      400,
    );
  }

  const updated = [...users];
  updated[idx] = { ...updated[idx], password: payload.new_password };
  saveMockUsers(updated);

  return {
    status: 'ok',
    detail: 'Password updated successfully.',
    access_token: buildMockToken(currentUser),
    token_type: 'bearer',
  };
}

export async function mockForgotPassword(
  payload: ForgotPasswordPayload,
): Promise<ForgotPasswordResponse> {
  const users = loadMockUsers();
  const normalizedEmail = payload.email.trim().toLowerCase();
  const found = users.find((entry) => entry.user.email.toLowerCase() === normalizedEmail);

  if (found) {
    const token = `mock-reset-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    const resets = loadMockResets().map((entry) =>
      entry.userId === found.user.id && !entry.used ? { ...entry, used: true } : entry,
    );
    resets.push({
      token,
      userId: found.user.id,
      expiresAtMs: Date.now() + 15 * 60 * 1000,
      used: false,
    });
    saveMockResets(resets);

    const origin =
      typeof window !== 'undefined' && window.location?.origin
        ? window.location.origin
        : 'http://localhost:5173';
    console.info(`[SecondLife Mock] Password reset link: ${origin}/reset-password?token=${token}`);
  }

  return { message: 'If that account exists, a reset link has been created' };
}

export async function mockResetPassword(
  payload: ResetPasswordPayload,
): Promise<ResetPasswordResponse> {
  if (payload.new_password.length < 8) {
    throw new ApiError('New password must be at least 8 characters long.', 'bad_request', 400);
  }

  const resets = loadMockResets();
  const idx = resets.findIndex(
    (entry) => entry.token === payload.token.trim() && !entry.used && entry.expiresAtMs > Date.now(),
  );
  if (idx < 0) {
    throw new ApiError('This password reset link is invalid or has expired.', 'bad_request', 400);
  }

  const resetEntry = resets[idx];
  const users = loadMockUsers();
  const userIdx = users.findIndex((entry) => entry.user.id === resetEntry.userId);
  if (userIdx < 0) {
    throw new ApiError('This password reset link is invalid or has expired.', 'bad_request', 400);
  }

  const updatedUsers = [...users];
  updatedUsers[userIdx] = { ...updatedUsers[userIdx], password: payload.new_password };
  saveMockUsers(updatedUsers);

  const updatedResets = [...resets];
  updatedResets[idx] = { ...resetEntry, used: true };
  saveMockResets(updatedResets);

  return {
    status: 'ok',
    message: 'Password has been reset. You can now log in with your new password.',
  };
}

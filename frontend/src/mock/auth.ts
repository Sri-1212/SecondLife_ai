import { ApiError } from '../errors';
import type { AuthResponse, LoginPayload, RegisterPayload, User } from '../types';

const MOCK_USERS_STORAGE_KEY = 'secondlife_mock_users_v1';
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

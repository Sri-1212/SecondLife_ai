import { ApiError } from './errors';
import type { ApiErrorKind, FriendlyErrorInfo } from './errors';
import {
  mockAcceptOffer,
  mockAdvisePaths,
  mockAnalyze,
  mockChangePassword,
  mockCompleteListing,
  mockCreateListing,
  mockCreateOffer,
  mockForgotPassword,
  mockGetHistory,
  mockGetIdeas,
  mockGetImpact,
  mockGetListing,
  mockGetPlan,
  mockListingOffers,
  mockLogin,
  mockMe,
  mockMyListings,
  mockMyOffers,
  mockPartnerListings,
  mockRefine,
  mockRegister,
  mockRejectOffer,
  mockResetPassword,
  mockSendFeedback,
} from './mock';
import {
  mockGetMarket,
  mockGetMarketItem,
  mockGetNewCount,
  mockReportListing,
  mockRequestToBuy,
} from './mock/market';
import type {
  AnalyzeResponse,
  AuthResponse,
  BuyRequestPayload,
  ChangePasswordPayload,
  ChangePasswordResponse,
  CreateListingPayload,
  CreateOfferPayload,
  FeedbackResponse,
  ForgotPasswordPayload,
  ForgotPasswordResponse,
  HistoryResponse,
  IdeasResponse,
  ImpactSummary,
  Listing,
  LoginPayload,
  MarketItem,
  MarketQueryParams,
  MarketResponse,
  Offer,
  PathAdvice,
  PathGoal,
  Plan,
  RefineResponse,
  RegisterPayload,
  ResetPasswordPayload,
  ResetPasswordResponse,
  User,
  UserProfile,
} from './types';

export { ApiError };
export type { ApiErrorKind, FriendlyErrorInfo };

const API_BASE = (
  (import.meta.env.VITE_API_URL as string | undefined)?.trim() || 'http://localhost:8000'
).replace(/\/+$/, '');
const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true';
const SESSION_STORAGE_KEY = 'secondlife_session_id';
const AUTH_TOKEN_STORAGE_KEY = 'secondlife_auth_token';

let memorySessionId: string | null = null;
let memoryAuthToken: string | null = null;

const RATE_LIMIT_MESSAGE = 'The AI is busy, please try again in a minute.';
const NETWORK_ERROR_MESSAGE =
  'Cannot reach the server. Please make sure the backend is running and check your connection.';
const INVALID_IMAGE_MESSAGE =
  'That file is not a valid photo. Please upload a JPEG, PNG, or WebP image.';

/** Read the saved JWT auth token from localStorage (safe in private mode). */
export function getAuthToken(): string | null {
  try {
    const stored = window.localStorage.getItem(AUTH_TOKEN_STORAGE_KEY);
    if (stored && stored.trim()) {
      memoryAuthToken = stored.trim();
      return memoryAuthToken;
    }
    return null;
  } catch {
    return memoryAuthToken;
  }
}

/** Persist or clear the JWT auth token in localStorage (safe in private mode). */
export function setAuthToken(token: string | null): void {
  const clean = token && token.trim() ? token.trim() : null;
  memoryAuthToken = clean;
  try {
    if (clean) {
      window.localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, clean);
    } else {
      window.localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
    }
  } catch {
    // Fall back to in-memory token only
  }
}

/** Convert any thrown value into a consistent title, category, and readable message. */
export function toFriendlyError(
  err: unknown,
  fallback = 'Something went wrong. Please try again.',
): FriendlyErrorInfo {
  if (err instanceof ApiError) {
    switch (err.kind) {
      case 'network':
        return { kind: 'network', title: 'Cannot reach server', message: err.message };
      case 'rate_limit':
        return { kind: 'rate_limit', title: 'AI is busy', message: err.message };
      case 'invalid_image':
        return { kind: 'invalid_image', title: 'Unsupported file', message: err.message };
      case 'unauthorized':
        return { kind: 'unauthorized', title: 'Sign in required', message: err.message };
      case 'forbidden':
        return { kind: 'forbidden', title: 'Access restricted', message: err.message };
      case 'conflict':
        return { kind: 'conflict', title: 'Action conflict', message: err.message };
      case 'not_found':
        return { kind: 'not_found', title: 'Not found', message: err.message };
      case 'server':
        return { kind: 'server', title: 'Server error', message: err.message };
      default:
        return { kind: err.kind, title: 'Request error', message: err.message };
    }
  }

  if (err instanceof Error && err.message.trim()) {
    return { kind: 'unknown', title: 'Something went wrong', message: err.message };
  }

  return { kind: 'unknown', title: 'Something went wrong', message: fallback };
}

function createUuid(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  // Simple fallback UUID v4 generator for older environments
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = Math.floor(Math.random() * 16);
    const v = c === 'x' ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

/** Return a persistent session UUID stored in localStorage (safe in private mode). */
export function getSessionId(): string {
  try {
    const existing = window.localStorage.getItem(SESSION_STORAGE_KEY);
    if (existing && existing.trim()) {
      return existing;
    }
    const fresh = createUuid();
    window.localStorage.setItem(SESSION_STORAGE_KEY, fresh);
    return fresh;
  } catch {
    if (!memorySessionId) {
      memorySessionId = createUuid();
    }
    return memorySessionId;
  }
}

function humanizeFieldError(field: string, rawMsg: string): string {
  const f = field.trim().toLowerCase();
  const m = rawMsg.replace(/^value error,\s*/i, '').trim();
  const ml = m.toLowerCase();

  if (f === 'city') {
    if (ml.includes('required') || ml.includes('at least 1') || ml.includes('empty')) {
      return 'Please enter your city.';
    }
    if (ml.includes('at most 100')) {
      return 'City must be 100 characters or fewer.';
    }
  }
  if (f === 'title') {
    if (ml.includes('required') || ml.includes('at least 1')) {
      return 'Please enter a listing title.';
    }
    if (ml.includes('at most 100')) {
      return 'Listing title must be 100 characters or fewer.';
    }
  }
  if (f === 'description' && ml.includes('at most 1000')) {
    return 'Listing description must be 1000 characters or fewer.';
  }
  if (f === 'price_expected_inr' || f === 'offer_price_inr') {
    return 'Price must be a valid non-negative number.';
  }
  if (f === 'email') {
    return 'Please enter a valid email address.';
  }
  if ((f === 'password' || f === 'new_password') && ml.includes('at least 8')) {
    return 'Password must be at least 8 characters long.';
  }
  if (f === 'current_password') {
    return 'Please enter your current password.';
  }
  if (f === 'org_name') {
    return 'Please enter your organisation name.';
  }
  if (f === 'org_type') {
    return 'Please choose an organisation type.';
  }
  if (f === 'item_id') {
    return 'Item reference is missing. Please inspect an item first.';
  }
  if (f === 'path') {
    return 'Please select a valid listing path (donate, sell, or recycle).';
  }

  if (!f) {
    return m || 'Please check your input and try again.';
  }
  const label = f.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase());
  return m ? `${label}: ${m}` : `${label} is invalid.`;
}

function formatValidationMessage(payload: unknown, rawMessage: string): string {
  if (payload && typeof payload === 'object') {
    const detail = (payload as Record<string, unknown>).detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const formatted = detail
        .map((entry) => {
          if (entry && typeof entry === 'object') {
            const rec = entry as { loc?: unknown[]; msg?: unknown };
            const locParts = Array.isArray(rec.loc)
              ? rec.loc.map(String).filter((part) => part !== 'body')
              : [];
            const field = locParts[locParts.length - 1] ?? '';
            const msg = typeof rec.msg === 'string' ? rec.msg : '';
            return humanizeFieldError(field, msg);
          }
          return typeof entry === 'string' ? entry : '';
        })
        .filter(Boolean);
      if (formatted.length > 0) {
        return formatted.join(' ');
      }
    }
  }

  const trimmed = rawMessage.trim();
  if (!trimmed || trimmed.startsWith('{') || trimmed.startsWith('[')) {
    return 'Please check the form fields and try again.';
  }

  const parts = trimmed
    .split(/\s*;\s*/)
    .map((part) => {
      const colonIdx = part.indexOf(':');
      if (colonIdx > 0) {
        const field = part.slice(0, colonIdx).trim();
        const msg = part.slice(colonIdx + 1).trim();
        if (/^[a-z0-9_.]+$/i.test(field)) {
          const leafField = field.split('.').pop() || field;
          return humanizeFieldError(leafField, msg);
        }
      }
      return humanizeFieldError('', part);
    })
    .filter(Boolean);

  return parts.length > 0 ? parts.join(' ') : 'Please check the form fields and try again.';
}

function extractRawMessage(payload: unknown): string {
  if (!payload || typeof payload !== 'object') {
    return '';
  }
  const record = payload as Record<string, unknown>;
  const detail = record.detail;

  if (typeof detail === 'string' && detail.trim()) {
    return detail.trim();
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const messages = detail
      .map((entry) => {
        if (entry && typeof entry === 'object' && 'msg' in entry) {
          return String((entry as { msg: unknown }).msg);
        }
        return typeof entry === 'string' ? entry : '';
      })
      .filter(Boolean);
    if (messages.length > 0) {
      return messages.join('; ');
    }
  }
  if (typeof record.error === 'string' && record.error.trim()) {
    return record.error.trim();
  }
  if (typeof record.message === 'string' && record.message.trim()) {
    return record.message.trim();
  }
  return '';
}

function buildApiError(payload: unknown, status: number, statusText: string, path: string): ApiError {
  const rawMessage = extractRawMessage(payload);
  const lower = rawMessage.toLowerCase();

  // 429 or upstream LLM quota exhaustion
  if (
    status === 429 ||
    lower.includes('quota') ||
    lower.includes('rate limit') ||
    lower.includes('too many requests') ||
    lower.includes('resource_exhausted')
  ) {
    return new ApiError(RATE_LIMIT_MESSAGE, 'rate_limit', status);
  }

  if (status === 401) {
    return new ApiError(
      rawMessage || 'Your session has expired. Please sign in again.',
      'unauthorized',
      status,
    );
  }

  if (status === 403) {
    return new ApiError(
      rawMessage || 'You do not have permission to perform this action.',
      'forbidden',
      status,
    );
  }

  if (status === 409) {
    return new ApiError(
      rawMessage || 'This action conflicts with the current state.',
      'conflict',
      status,
    );
  }

  if (status === 422) {
    return new ApiError(
      formatValidationMessage(payload, rawMessage),
      'bad_request',
      status,
    );
  }

  // Non-image or corrupted image rejection
  if (
    status === 415 ||
    (status === 400 &&
      (lower.includes('image') ||
        lower.includes('jpeg') ||
        lower.includes('png') ||
        lower.includes('webp') ||
        lower.includes('corrupt')))
  ) {
    return new ApiError(rawMessage || INVALID_IMAGE_MESSAGE, 'invalid_image', status);
  }

  if (status === 404) {
    const msg =
      rawMessage && rawMessage !== 'Not Found'
        ? rawMessage
        : `Endpoint ${path} is not available on the backend yet (404).`;
    return new ApiError(msg, 'not_found', status);
  }

  if (status >= 500) {
    return new ApiError(
      rawMessage || 'The server ran into a problem. Please try again in a moment.',
      'server',
      status,
    );
  }

  return new ApiError(
    rawMessage || `Request failed (${status}${statusText ? ` ${statusText}` : ''}).`,
    status >= 400 && status < 500 ? 'bad_request' : 'unknown',
    status,
  );
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    throw new ApiError(NETWORK_ERROR_MESSAGE, 'network');
  }

  const headers = new Headers(init?.headers);
  const token = getAuthToken();
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers,
    });
  } catch {
    throw new ApiError(NETWORK_ERROR_MESSAGE, 'network');
  }

  let payload: unknown = null;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
  } else {
    const text = await response.text().catch(() => '');
    if (text) {
      payload = { detail: text };
    }
  }

  if (!response.ok) {
    throw buildApiError(payload, response.status, response.statusText, path);
  }

  return payload as T;
}

function unwrapList<T>(payload: unknown, keys: string[]): T[] {
  if (Array.isArray(payload)) {
    return payload as T[];
  }
  if (payload && typeof payload === 'object') {
    const record = payload as Record<string, unknown>;
    for (const key of keys) {
      if (Array.isArray(record[key])) {
        return record[key] as T[];
      }
    }
  }
  return [];
}

/** Upload an object photo for condition inspection and hazard screening. */
export async function analyze(file: File, sessionId?: string): Promise<AnalyzeResponse> {
  const activeSession = sessionId || getSessionId();
  if (USE_MOCK) {
    return mockAnalyze(file, activeSession);
  }
  const formData = new FormData();
  formData.append('image', file);
  formData.append('session_id', activeSession);

  return requestJson<AnalyzeResponse>('/api/analyze', {
    method: 'POST',
    body: formData,
  });
}

/** Request PFAR-ranked upcycling and reuse ideas for an inspected item. */
export async function getIdeas(itemId: string, profile: UserProfile): Promise<IdeasResponse> {
  if (USE_MOCK) {
    return mockGetIdeas(itemId, profile);
  }
  return requestJson<IdeasResponse>('/api/ideas', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      item_id: itemId,
      profile,
    }),
  });
}

/** Generate a step-by-step DIY plan and grounded BOM for a chosen idea. */
export async function getPlan(
  itemId: string,
  ideaId: string,
  profile: UserProfile,
  language = 'en',
): Promise<Plan> {
  if (USE_MOCK) {
    return mockGetPlan(itemId, ideaId, profile);
  }
  return requestJson<Plan>('/api/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      item_id: itemId,
      idea_id: ideaId,
      profile,
      language,
    }),
  });
}

/** Refine profile constraints via chat and re-rank cached ideas via PFAR. */
export async function refine(
  itemId: string,
  message: string,
  profile: UserProfile,
  sessionId?: string,
): Promise<RefineResponse> {
  if (USE_MOCK) {
    return mockRefine(itemId, message, profile);
  }
  return requestJson<RefineResponse>('/api/refine', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      item_id: itemId,
      message,
      profile,
      session_id: sessionId || getSessionId(),
    }),
  });
}

/** Submit a rating and optional comment for an idea to update PFAR weights. */
export async function sendFeedback(
  itemId: string,
  ideaId: string,
  rating: number,
  comment = '',
  built = false,
  sessionId?: string,
): Promise<FeedbackResponse> {
  if (USE_MOCK) {
    return mockSendFeedback();
  }
  return requestJson<FeedbackResponse>('/api/feedback', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      session_id: sessionId || getSessionId(),
      item_id: itemId,
      idea_id: ideaId,
      rating,
      comment,
      built,
    }),
  });
}

/** Fetch past analyzed items and plans for the current session. */
export async function getHistory(sessionId: string): Promise<HistoryResponse> {
  if (USE_MOCK) {
    return mockGetHistory(sessionId);
  }
  const query = new URLSearchParams({ session_id: sessionId });
  return requestJson<HistoryResponse>(`/api/history?${query.toString()}`);
}

/* ---------------- Phase 2 API Functions ---------------- */

/** Register a citizen or partner account. */
export async function register(payload: RegisterPayload): Promise<AuthResponse> {
  if (USE_MOCK) {
    return mockRegister(payload);
  }
  return requestJson<AuthResponse>('/api/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

/** Log in with email and password to receive a JWT and user object. */
export async function login(payload: LoginPayload): Promise<AuthResponse> {
  if (USE_MOCK) {
    return mockLogin(payload);
  }
  return requestJson<AuthResponse>('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

/** Fetch the currently authenticated user profile from /api/auth/me. */
export async function me(): Promise<User> {
  if (USE_MOCK) {
    return mockMe(getAuthToken());
  }
  return requestJson<User>('/api/auth/me');
}

/** Change password for the currently signed-in user. */
export async function changePassword(
  payload: ChangePasswordPayload,
): Promise<ChangePasswordResponse> {
  if (USE_MOCK) {
    return mockChangePassword(payload, getAuthToken());
  }
  return requestJson<ChangePasswordResponse>('/api/auth/change-password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

/** Request a password reset link by email (always returns a generic confirmation). */
export async function forgotPassword(
  payload: ForgotPasswordPayload,
): Promise<ForgotPasswordResponse> {
  if (USE_MOCK) {
    return mockForgotPassword(payload);
  }
  return requestJson<ForgotPasswordResponse>('/api/auth/forgot-password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

/** Complete a password reset using a token from the reset email link. */
export async function resetPassword(
  payload: ResetPasswordPayload,
): Promise<ResetPasswordResponse> {
  if (USE_MOCK) {
    return mockResetPassword(payload);
  }
  return requestJson<ResetPasswordResponse>('/api/auth/reset-password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

/** Run the Circular Path Advisor (Make, Donate, Sell, Recycle) for an item. */
export async function advisePaths(
  itemId: string,
  goal: PathGoal,
  city?: string,
): Promise<PathAdvice> {
  if (USE_MOCK) {
    return mockAdvisePaths(itemId, goal, city);
  }
  return requestJson<PathAdvice>('/api/paths/advise', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      item_id: itemId,
      goal,
      city,
    }),
  });
}

/** Publish a donate, sell, or recycle listing as a logged-in citizen. */
export async function createListing(payload: CreateListingPayload): Promise<Listing> {
  if (USE_MOCK) {
    return mockCreateListing(payload, getAuthToken());
  }
  return requestJson<Listing>('/api/listings', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

/** List the current citizen's published listings with offer counts. */
export async function myListings(): Promise<Listing[]> {
  if (USE_MOCK) {
    return mockMyListings(getAuthToken());
  }
  const data = await requestJson<unknown>('/api/listings/mine');
  return unwrapList<Listing>(data, ['listings', 'items']);
}

/** List open listings matching the verified partner's type and city. */
export async function partnerListings(city?: string): Promise<Listing[]> {
  if (USE_MOCK) {
    return mockPartnerListings(city, getAuthToken());
  }
  const query = city && city.trim() ? `?${new URLSearchParams({ city: city.trim() }).toString()}` : '';
  const data = await requestJson<unknown>(`/api/listings${query}`);
  return unwrapList<Listing>(data, ['listings', 'items']);
}

/** Fetch a single listing detail (owner or eligible verified partner). */
export async function getListing(listingId: string): Promise<Listing> {
  if (USE_MOCK) {
    return mockGetListing(listingId, getAuthToken());
  }
  return requestJson<Listing>(`/api/listings/${encodeURIComponent(listingId)}`);
}

/** Send an offer or pickup claim on an open listing as a verified partner. */
export async function createOffer(
  listingId: string,
  payload: CreateOfferPayload,
): Promise<Offer> {
  if (USE_MOCK) {
    return mockCreateOffer(listingId, payload, getAuthToken());
  }
  return requestJson<Offer>(`/api/listings/${encodeURIComponent(listingId)}/offers`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

/** Fetch offers received for a citizen's listing. */
export async function listingOffers(listingId: string): Promise<Offer[]> {
  if (USE_MOCK) {
    return mockListingOffers(listingId);
  }
  const data = await requestJson<unknown>(
    `/api/listings/${encodeURIComponent(listingId)}/offers`,
  );
  return unwrapList<Offer>(data, ['offers', 'items']);
}

/** Accept a partner offer on a listing (rejects other pending offers). */
export async function acceptOffer(offerId: string): Promise<Offer> {
  if (USE_MOCK) {
    return mockAcceptOffer(offerId);
  }
  return requestJson<Offer>(`/api/offers/${encodeURIComponent(offerId)}/accept`, {
    method: 'POST',
  });
}

/** Reject a partner offer on a listing. */
export async function rejectOffer(offerId: string): Promise<Offer> {
  if (USE_MOCK) {
    return mockRejectOffer(offerId);
  }
  return requestJson<Offer>(`/api/offers/${encodeURIComponent(offerId)}/reject`, {
    method: 'POST',
  });
}

/** Mark a claimed listing as completed by the citizen owner. */
export async function completeListing(listingId: string): Promise<Listing> {
  if (USE_MOCK) {
    return mockCompleteListing(listingId);
  }
  return requestJson<Listing>(`/api/listings/${encodeURIComponent(listingId)}/complete`, {
    method: 'POST',
  });
}

/** List offers sent by the authenticated partner. */
export async function myOffers(): Promise<Offer[]> {
  if (USE_MOCK) {
    return mockMyOffers(getAuthToken());
  }
  const data = await requestJson<unknown>('/api/offers/mine');
  return unwrapList<Offer>(data, ['offers', 'items']);
}

/** Fetch cumulative personal/session impact counters. */
export async function getImpact(sessionId?: string): Promise<ImpactSummary> {
  if (USE_MOCK) {
    return mockGetImpact();
  }
  if (getAuthToken() && !sessionId) {
    return requestJson<ImpactSummary>('/api/impact');
  }
  const sid = sessionId || getSessionId();
  const query = new URLSearchParams({ session_id: sid });
  return requestJson<ImpactSummary>(`/api/impact?${query.toString()}`);
}

/* ---------------- Phase 3: Marketplace API Functions ---------------- */

function prefixImageUrl(item: MarketItem): MarketItem {
  if (!item.image_url || /^https?:\/\//i.test(item.image_url)) {
    return item;
  }
  const path = item.image_url.startsWith('/') ? item.image_url : `/${item.image_url}`;
  return {
    ...item,
    image_url: `${API_BASE}${path}`,
  };
}

/** Browse public open sell listings with search, filters, sorting, and pagination. */
export async function getMarket(params: MarketQueryParams = {}): Promise<MarketResponse> {
  if (USE_MOCK) {
    return mockGetMarket(params);
  }
  const search = new URLSearchParams();
  if (params.query?.trim()) search.set('query', params.query.trim());
  if (params.category?.trim()) search.set('category', params.category.trim());
  if (params.city?.trim()) search.set('city', params.city.trim());
  if (params.max_price !== undefined && params.max_price !== null) {
    search.set('max_price', String(params.max_price));
  }
  if (params.condition?.trim()) search.set('condition', params.condition.trim());
  if (params.sort) search.set('sort', params.sort);
  if (params.limit !== undefined) search.set('limit', String(params.limit));
  if (params.offset !== undefined) search.set('offset', String(params.offset));

  const qs = search.toString();
  const res = await requestJson<MarketResponse>(`/api/market${qs ? `?${qs}` : ''}`);
  return {
    items: (res.items || []).map(prefixImageUrl),
    total: res.total ?? 0,
  };
}

/** Fetch a single public Marketplace listing by ID. */
export async function getMarketItem(id: string): Promise<MarketItem> {
  if (USE_MOCK) {
    return mockGetMarketItem(id);
  }
  const item = await requestJson<MarketItem>(`/api/market/${encodeURIComponent(id)}`);
  return prefixImageUrl(item);
}

/** Poll count of new open sell listings created after the given ISO timestamp. */
export async function getNewCount(since: string): Promise<{ count: number }> {
  if (USE_MOCK) {
    return mockGetNewCount(since);
  }
  const qs = new URLSearchParams({ since }).toString();
  return requestJson<{ count: number }>(`/api/market/new_count?${qs}`);
}

/** Send a citizen buy request on an open Marketplace listing (login required). */
export async function requestToBuy(id: string, payload: BuyRequestPayload): Promise<Offer> {
  if (USE_MOCK) {
    return mockRequestToBuy(id, payload, getAuthToken());
  }
  return requestJson<Offer>(`/api/market/${encodeURIComponent(id)}/buy-request`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

/** Report an inappropriate Marketplace listing (login required; 3 reports hide it). */
export async function reportListing(
  id: string,
  reason: string,
): Promise<{ status: string; hidden: boolean }> {
  if (USE_MOCK) {
    return mockReportListing(id, reason, getAuthToken());
  }
  return requestJson<{ status: string; hidden: boolean }>(
    `/api/market/${encodeURIComponent(id)}/report`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reason }),
    },
  );
}

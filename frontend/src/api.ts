import type {
  AnalyzeResponse,
  FeedbackResponse,
  HistoryResponse,
  IdeasResponse,
  PlanResponse,
  RefineResponse,
  UserProfile,
} from './types';

const API_BASE = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '');
const SESSION_STORAGE_KEY = 'secondlife_session_id';

let memorySessionId: string | null = null;

export type ApiErrorKind =
  | 'network'
  | 'rate_limit'
  | 'invalid_image'
  | 'not_found'
  | 'server'
  | 'bad_request'
  | 'unknown';

/** Typed error returned by API helpers with a user-friendly message and category. */
export class ApiError extends Error {
  kind: ApiErrorKind;
  status?: number;

  constructor(message: string, kind: ApiErrorKind = 'unknown', status?: number) {
    super(message);
    this.name = 'ApiError';
    this.kind = kind;
    this.status = status;
  }
}

export interface FriendlyErrorInfo {
  kind: ApiErrorKind;
  title: string;
  message: string;
}

const RATE_LIMIT_MESSAGE = 'The AI is busy, please try again in a minute.';
const NETWORK_ERROR_MESSAGE =
  'Cannot reach the server. Please make sure the backend is running and check your connection.';
const INVALID_IMAGE_MESSAGE =
  'That file is not a valid photo. Please upload a JPEG, PNG, or WebP image.';

/** Convert any thrown value into a consistent title, category, and readable message. */
export function toFriendlyError(err: unknown, fallback = 'Something went wrong. Please try again.'): FriendlyErrorInfo {
  if (err instanceof ApiError) {
    switch (err.kind) {
      case 'network':
        return { kind: 'network', title: 'Cannot reach server', message: err.message };
      case 'rate_limit':
        return { kind: 'rate_limit', title: 'AI is busy', message: err.message };
      case 'invalid_image':
        return { kind: 'invalid_image', title: 'Unsupported file', message: err.message };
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

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, init);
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

/** Upload an object photo for condition inspection and hazard screening. */
export async function analyze(file: File, sessionId?: string): Promise<AnalyzeResponse> {
  const formData = new FormData();
  formData.append('image', file);
  formData.append('session_id', sessionId || getSessionId());

  return requestJson<AnalyzeResponse>('/api/analyze', {
    method: 'POST',
    body: formData,
  });
}

/** Request PFAR-ranked upcycling and reuse ideas for an inspected item. */
export async function getIdeas(itemId: string, profile: UserProfile): Promise<IdeasResponse> {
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
): Promise<PlanResponse> {
  return requestJson<PlanResponse>('/api/plan', {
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
  const query = new URLSearchParams({ session_id: sessionId });
  return requestJson<HistoryResponse>(`/api/history?${query.toString()}`);
}

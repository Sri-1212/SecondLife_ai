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

function extractErrorMessage(payload: unknown, status: number, statusText: string, path: string): string {
  if (payload && typeof payload === 'object') {
    const record = payload as Record<string, unknown>;
    const detail = record.detail;
    if (typeof detail === 'string' && detail.trim()) {
      if (status === 404 && detail === 'Not Found') {
        return `Endpoint ${path} is not available on the backend yet (404).`;
      }
      return detail;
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
    if (typeof record.message === 'string' && record.message.trim()) {
      return record.message;
    }
  }
  return `Request failed (${status}${statusText ? ` ${statusText}` : ''}).`;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, init);
  } catch {
    throw new Error(
      `Could not reach the server at ${API_BASE}. Make sure the backend is running.`,
    );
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
    throw new Error(extractErrorMessage(payload, response.status, response.statusText, path));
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

export type ApiErrorKind =
  | 'network'
  | 'rate_limit'
  | 'invalid_image'
  | 'unauthorized'
  | 'forbidden'
  | 'conflict'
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

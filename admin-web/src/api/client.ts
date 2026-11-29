export interface Identity {
  account_id: string | null;
  username: string;
  role: 'admin' | 'super_admin';
}

export interface LoginResponse extends Identity { session_token: string }
export interface OperationalStatus {
  state: string | null;
  last_heartbeat: string | null;
  listening: boolean | null;
  listening_desired: boolean | null;
  bot_delivery_state: string | null;
  bot_delivery_error: string | null;
  queue_counts: Record<string, number> | null;
}
export interface PagedCount { total: number }
export interface PerformanceList { items: unknown[] }

export class ApiError extends Error {
  constructor(public status: number, message: string, public detail: unknown) {
    super(message);
    this.name = 'ApiError';
  }
}

export const credentialKeys = ['dzmm-admin-token', 'dzmm-admin-session', 'dzmm-admin-identity'] as const;
export function clearCredentials() {
  credentialKeys.forEach(key => sessionStorage.removeItem(key));
}
export function hasCredentials() {
  return Boolean(sessionStorage.getItem(credentialKeys[0]) || sessionStorage.getItem(credentialKeys[1]));
}

function extractMessage(detail: unknown): string {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map(extractMessage).join('；');
  if (detail && typeof detail === 'object') {
    const item = detail as Record<string, unknown>;
    return extractMessage(item.detail ?? item.message ?? item.msg ?? '请求失败');
  }
  return '请求失败，请稍后重试';
}

export interface RequestOptions extends Omit<RequestInit, 'body'> {
  body?: unknown;
  responseType?: 'json' | 'blob';
  anonymous?: boolean;
  token?: string;
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, responseType = 'json', anonymous = false, token: explicitToken, ...init } = options;
  const headers = new Headers(init.headers);
  headers.set('Accept', 'application/json');
  // The backend rejects requests carrying both credentials. Match legacy token precedence.
  if (!anonymous) {
    const token = explicitToken ?? sessionStorage.getItem(credentialKeys[0]);
    const session = sessionStorage.getItem(credentialKeys[1]);
    headers.delete('X-Admin-Token');
    headers.delete('X-Admin-Session');
    if (token) headers.set('X-Admin-Token', token);
    else if (session) headers.set('X-Admin-Session', session);
  }
  const rawBody = body instanceof FormData || body instanceof Blob;
  if (body !== undefined && !rawBody) headers.set('Content-Type', 'application/json');
  const response = await fetch(path, { ...init, headers, body: body === undefined ? undefined : rawBody ? body : JSON.stringify(body) });
  if (!response.ok) {
    const raw = await response.text();
    let detail: unknown = raw;
    try { detail = JSON.parse(raw); } catch { /* Plain-text proxy errors are supported. */ }
    const message = response.status === 409
      ? `版本冲突：配置已更新，请刷新后重试。${extractMessage(detail)}`
      : extractMessage(detail);
    if (response.status === 401 && !anonymous && explicitToken === undefined) {
      clearCredentials();
      window.dispatchEvent(new Event('admin:unauthorized'));
    }
    if (response.status === 409) window.dispatchEvent(new CustomEvent('admin:conflict', { detail: message }));
    throw new ApiError(response.status, message, detail);
  }
  if (response.status === 204) return undefined as T;
  if (responseType === 'blob') return await response.blob() as T;
  return response.json() as Promise<T>;
}

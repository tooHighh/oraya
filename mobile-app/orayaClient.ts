import * as SecureStore from 'expo-secure-store';

const CONFIG_KEY = 'oraya.local-backend.v1';
const COOKIE_KEY = 'oraya.memory-cookie.v1';

export type ConnectionSettings = { baseUrl: string; roomToken: string };

export class OrayaRequestError extends Error {
  constructor(message: string, readonly code: string, readonly status = 0) { super(message); this.name = 'OrayaRequestError'; }
}

export function normalizeBaseUrl(value: string): string {
  const url = new URL(value.trim());
  if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash || (url.pathname !== '/' && url.pathname !== '')) {
    throw new Error('Use the Oraya HTTPS server address, such as https://oraya.example.com.');
  }
  return url.origin;
}

export async function saveConnectionSettings(value: ConnectionSettings): Promise<void> {
  const settings = { baseUrl: normalizeBaseUrl(value.baseUrl), roomToken: value.roomToken.trim() };
  if (settings.roomToken.length < 16 || settings.roomToken.length > 512) throw new Error('Enter the complete Oraya pairing code.');
  await SecureStore.setItemAsync(CONFIG_KEY, JSON.stringify(settings));
}

export async function loadConnectionSettings(): Promise<ConnectionSettings | null> {
  const raw = await SecureStore.getItemAsync(CONFIG_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as ConnectionSettings;
    return { baseUrl: normalizeBaseUrl(parsed.baseUrl), roomToken: parsed.roomToken };
  } catch {
    await SecureStore.deleteItemAsync(CONFIG_KEY);
    return null;
  }
}

export async function forgetConnectionSettings(): Promise<void> {
  await Promise.all([SecureStore.deleteItemAsync(CONFIG_KEY), SecureStore.deleteItemAsync(COOKIE_KEY)]);
}

export class OrayaClient {
  private settings: ConnectionSettings | null = null;
  private clientId: string | null = null;
  private memoryCookie: string | null = null;
  private readonly pending = new Set<AbortController>();

  async configure(settings: ConnectionSettings): Promise<void> {
    this.settings = { baseUrl: normalizeBaseUrl(settings.baseUrl), roomToken: settings.roomToken };
    this.memoryCookie = await SecureStore.getItemAsync(COOKIE_KEY);
  }

  get connected(): boolean { return !!this.settings && !!this.clientId; }
  get hasSettings(): boolean { return !!this.settings; }
  get phoneClientId(): string | null { return this.clientId; }

  cancelPending(): void { for (const controller of this.pending) controller.abort(); this.pending.clear(); }

  async join(): Promise<void> {
    if (!this.settings) throw new Error('Connect to an Oraya server in Settings first.');
    if (this.clientId) return;
    const response = await this.request('/api/join', { method: 'POST', body: { role: 'phone' }, needsClient: false });
    this.clientId = response.clientId;
  }

  async leave(): Promise<void> {
    const clientId = this.clientId;
    this.clientId = null;
    if (clientId && this.settings) {
      try { await this.request('/api/leave', { method: 'POST', body: { clientId }, needsClient: false }); } catch { /* lease expires safely */ }
    }
  }

  async json<T = any>(path: string, body: Record<string, unknown>): Promise<T> {
    return this.request(path, { method: 'POST', body }) as Promise<T>;
  }

  async upload<T = any>(path: string, image: Blob, headers: Record<string, string>): Promise<T> {
    return this.request(path, { method: 'POST', body: image, headers }) as Promise<T>;
  }

  private async request(path: string, options: { method: string; body: Record<string, unknown> | Blob; needsClient?: boolean; headers?: Record<string, string> }): Promise<any> {
    if (!this.settings) throw new Error('Connect to an Oraya server in Settings first.');
    if (options.needsClient !== false && !this.clientId) throw new Error('Reconnect the Oraya phone session.');
    const headers: Record<string, string> = {
      Authorization: `Bearer ${this.settings.roomToken}`,
      'X-Oraya-Native': 'react-native',
      ...(this.clientId ? { 'X-Oraya-Client': this.clientId } : {}),
      ...(options.body instanceof Blob ? {} : { 'Content-Type': 'application/json' }),
      ...(this.memoryCookie ? { Cookie: this.memoryCookie } : {}),
      ...options.headers,
    };
    const controller = new AbortController();
    this.pending.add(controller);
    let expired = false;
    const timeout = setTimeout(() => { expired = true; controller.abort(); }, path === '/api/visual-answer' || path === '/api/read-text' ? 30000 : 12000);
    let response: Response;
    let result: any;
    let setCookie: string | null;
    try {
      response = await fetch(`${this.settings.baseUrl}${path}`, {
        method: options.method,
        headers,
        body: options.body instanceof Blob ? options.body : JSON.stringify(options.body),
        credentials: 'omit', signal: controller.signal,
      });
      setCookie = response.headers.get('set-cookie');
      result = await response.json().catch(() => ({}));
    } catch (error) {
      if (expired) throw new OrayaRequestError('Request timed out. Retry when the service is reachable.', 'backend_timeout', 408);
      if ((error as { name?: string })?.name === 'AbortError') throw new OrayaRequestError('Request was cancelled.', 'aborted');
      throw new OrayaRequestError('Network connection unavailable.', 'network_unavailable');
    } finally { clearTimeout(timeout); this.pending.delete(controller); }
    if (setCookie && path === '/api/memory/recover') {
      const pair = setCookie.split(';', 1)[0];
      if (pair.includes('=')) {
        this.memoryCookie = pair;
        await SecureStore.setItemAsync(COOKIE_KEY, pair);
      }
    }
    if (!response.ok) {
      const code = result.error?.code || '';
      const expiredPhoneSession = options.needsClient !== false && code === 'phone_session' && [403, 410].includes(response.status);
      if (expiredPhoneSession) this.clientId = null;
      throw new OrayaRequestError(result.error?.message || result.error || `Oraya server returned ${response.status}.`, expiredPhoneSession ? 'session_expired' : code, response.status);
    }
    return result;
  }
}

export function newRequestId(): string {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (char) => {
    const random = Math.floor(Math.random() * 16);
    return (char === 'x' ? random : (random & 0x3) | 0x8).toString(16);
  });
}

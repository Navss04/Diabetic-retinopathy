import { cookies } from 'next/headers';
import { NextResponse } from 'next/server';

export const AUTH_COOKIE_NAME = process.env.AUTH_COOKIE_NAME || 'dr_token';
export const AUTH_COOKIE_MAX_AGE = parsePositiveInt(
  process.env.AUTH_COOKIE_MAX_AGE,
  60 * 60 * 24 * 7
);

type CookieSameSite = 'lax' | 'strict' | 'none';

function parsePositiveInt(raw: string | undefined, fallback: number): number {
  if (!raw) return fallback;
  const parsed = Number.parseInt(raw, 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

export function getAuthCookiePath(): string {
  return process.env.AUTH_COOKIE_PATH || '/';
}

export function getAuthCookieSameSite(): CookieSameSite {
  const raw = (process.env.AUTH_COOKIE_SAMESITE || 'lax').trim().toLowerCase();
  if (raw === 'strict' || raw === 'none' || raw === 'lax') {
    return raw;
  }
  return 'lax';
}

export function getFastApiBaseUrl(): string {
  return (process.env.FASTAPI_URL || 'http://127.0.0.1:8000').replace(/\/+$/, '');
}

export async function getAuthTokenFromCookies(): Promise<string | undefined> {
  const cookieStore = await cookies();
  return cookieStore.get(AUTH_COOKIE_NAME)?.value;
}

export function isSecureRequest(request?: Request): boolean {
  if (process.env.NODE_ENV === 'production') {
    if (process.env.COOKIE_SECURE === 'false') {
      throw new Error('COOKIE_SECURE=false is not permitted in production');
    }
    return true;
  }

  if (process.env.COOKIE_SECURE === 'true') return true;
  if (process.env.COOKIE_SECURE === 'false') return false;
  if (request) {
    if (process.env.TRUST_PROXY_HEADERS === 'true') {
      const proto = request.headers.get('x-forwarded-proto');
      if (proto?.split(',')[0].trim().toLowerCase() === 'https') return true;
    }
    try {
      if (new URL(request.url).protocol === 'https:') return true;
    } catch {
      // Ignore malformed URL
    }
  }
  return false;
}

function buildCookieAttributes(secure: boolean, maxAge: number) {
  const sameSite = getAuthCookieSameSite();
  return {
    httpOnly: true,
    secure: sameSite === 'none' ? true : secure,
    sameSite,
    path: getAuthCookiePath(),
    maxAge,
  };
}

export function setAuthCookie(
  response: NextResponse,
  token: string,
  secure = false,
  maxAgeSeconds = AUTH_COOKIE_MAX_AGE
): void {
  const resolvedMaxAge =
    Number.isFinite(maxAgeSeconds) && maxAgeSeconds > 0
      ? Math.floor(maxAgeSeconds)
      : AUTH_COOKIE_MAX_AGE;
  response.cookies.set(
    AUTH_COOKIE_NAME,
    token,
    buildCookieAttributes(secure, resolvedMaxAge)
  );
}

export function clearAuthCookie(response: NextResponse, secure = false): void {
  response.cookies.set(AUTH_COOKIE_NAME, '', buildCookieAttributes(secure, 0));
}

interface ProxyOptions {
  method?: string;
  body?: BodyInit | null;
  contentType?: string;
  requireAuth?: boolean;
}

export async function proxyToFastApi(
  path: string,
  options: ProxyOptions = {}
): Promise<Response> {
  const { method = 'GET', body = null, contentType, requireAuth = true } = options;
  const headers = new Headers();

  if (requireAuth) {
    const token = await getAuthTokenFromCookies();
    if (!token) {
      return NextResponse.json(
        { detail: 'Authentication required' },
        { status: 401 }
      );
    }
    headers.set('Authorization', `Bearer ${token}`);
  }

  if (contentType) {
    headers.set('Content-Type', contentType);
  }

  const targetUrl = `${getFastApiBaseUrl()}${path}`;
  try {
    return await fetch(targetUrl, {
      method,
      headers,
      body,
      cache: 'no-store',
    });
  } catch {
    return NextResponse.json(
      { detail: 'Backend service is unavailable' },
      { status: 502 }
    );
  }
}

export async function forwardJsonResponse(
  backendRes: Response,
  request?: Request
): Promise<NextResponse> {
  const text = await backendRes.text();
  let parsed: unknown = {};
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = { detail: text };
    }
  }

  const response = NextResponse.json(parsed, { status: backendRes.status });
  if (backendRes.status === 401) {
    clearAuthCookie(response, isSecureRequest(request));
  }
  return response;
}

export async function forwardBinaryResponse(
  backendRes: Response,
  request?: Request
): Promise<NextResponse> {
  if (!backendRes.ok) {
    return forwardJsonResponse(backendRes, request);
  }

  const buffer = await backendRes.arrayBuffer();
  const headers = new Headers();
  const contentType = backendRes.headers.get('content-type');
  const contentDisposition = backendRes.headers.get('content-disposition');
  if (contentType) headers.set('Content-Type', contentType);
  if (contentDisposition) headers.set('Content-Disposition', contentDisposition);
  headers.set('Cache-Control', 'private, no-store');

  return new NextResponse(buffer, {
    status: backendRes.status,
    headers,
  });
}

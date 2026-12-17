import { NextRequest, NextResponse } from 'next/server';
import { isSecureRequest, proxyToFastApi, setAuthCookie } from '@/lib/server-proxy';

export async function POST(request: NextRequest) {
  let bodyText = '';
  try {
    const body = await request.json();
    if (!body?.email || !body?.password) {
      return NextResponse.json(
        { detail: 'Email and password are required' },
        { status: 400 }
      );
    }
    bodyText = JSON.stringify({ email: body.email, password: body.password });
  } catch {
    return NextResponse.json({ detail: 'Invalid request payload' }, { status: 400 });
  }

  const backendRes = await proxyToFastApi('/auth/login', {
    method: 'POST',
    body: bodyText,
    contentType: 'application/json',
    requireAuth: false,
  });

  const text = await backendRes.text();
  let parsed: Record<string, unknown> = {};
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = { detail: text };
    }
  }

  if (!backendRes.ok) {
    return NextResponse.json(parsed, { status: backendRes.status });
  }

  const accessToken = parsed.access_token;
  if (typeof accessToken !== 'string' || !accessToken) {
    return NextResponse.json(
      { detail: 'Authentication token missing from backend response' },
      { status: 502 }
    );
  }

  // Never expose raw JWT to browser JavaScript; store exclusively in httpOnly cookie
  const expiresIn =
    typeof parsed.expires_in === 'number' && parsed.expires_in > 0
      ? parsed.expires_in
      : undefined;
  const response = NextResponse.json({ user: parsed.user }, { status: 200 });
  setAuthCookie(response, accessToken, isSecureRequest(request), expiresIn);
  return response;
}

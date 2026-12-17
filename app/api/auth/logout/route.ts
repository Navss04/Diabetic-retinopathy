import { NextRequest, NextResponse } from 'next/server';
import {
  clearAuthCookie,
  isSecureRequest,
  proxyToFastApi,
} from '@/lib/server-proxy';

export async function POST(request: NextRequest) {
  let backendRes: Response | null = null;
  try {
    backendRes = await proxyToFastApi('/auth/logout', {
      method: 'POST',
      requireAuth: true,
    });
  } catch {
    backendRes = null;
  }

  const secure = isSecureRequest(request);

  if (backendRes?.ok) {
    const response = NextResponse.json(
      { success: true, server_revoked: true },
      { status: 200 }
    );
    clearAuthCookie(response, secure);
    return response;
  }

  if (backendRes?.status === 401) {
    const response = NextResponse.json(
      { success: true, server_revoked: false, detail: 'Session cleared' },
      { status: 200 }
    );
    clearAuthCookie(response, secure);
    return response;
  }

  const statusCode = backendRes?.status && backendRes.status >= 400 ? backendRes.status : 502;
  const response = NextResponse.json(
    {
      success: false,
      server_revoked: false,
      detail: 'Browser session cleared, but server-side token revocation could not be confirmed',
    },
    { status: statusCode }
  );
  clearAuthCookie(response, secure);
  return response;
}

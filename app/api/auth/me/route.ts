import { NextRequest } from 'next/server';
import { forwardJsonResponse, proxyToFastApi } from '@/lib/server-proxy';

export async function GET(request: NextRequest) {
  const backendRes = await proxyToFastApi('/auth/me', { method: 'GET' });
  return forwardJsonResponse(backendRes, request);
}

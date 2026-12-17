import { NextRequest } from 'next/server';
import { forwardJsonResponse, proxyToFastApi } from '@/lib/server-proxy';

export async function GET(request: NextRequest) {
  const query = request.nextUrl.search;
  const backendRes = await proxyToFastApi(`/reports${query}`, { method: 'GET' });
  return forwardJsonResponse(backendRes);
}

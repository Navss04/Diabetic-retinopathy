import { NextRequest, NextResponse } from 'next/server';
import { forwardJsonResponse, proxyToFastApi } from '@/lib/server-proxy';

export async function GET(
  _request: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const backendRes = await proxyToFastApi(`/cases/${encodeURIComponent(id)}`, {
    method: 'GET',
  });
  return forwardJsonResponse(backendRes);
}

export async function PATCH(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  let bodyText = '';
  try {
    const body = await request.json();
    bodyText = JSON.stringify(body);
  } catch {
    return NextResponse.json({ detail: 'Invalid request payload' }, { status: 400 });
  }

  const backendRes = await proxyToFastApi(`/cases/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: bodyText,
    contentType: 'application/json',
  });
  return forwardJsonResponse(backendRes);
}

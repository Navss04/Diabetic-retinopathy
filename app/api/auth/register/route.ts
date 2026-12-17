import { NextRequest, NextResponse } from 'next/server';
import { forwardJsonResponse, proxyToFastApi } from '@/lib/server-proxy';

export async function POST(request: NextRequest) {
  let bodyText = '';
  try {
    const body = await request.json();
    bodyText = JSON.stringify(body);
  } catch {
    return NextResponse.json({ detail: 'Invalid request payload' }, { status: 400 });
  }

  const backendRes = await proxyToFastApi('/auth/register', {
    method: 'POST',
    body: bodyText,
    contentType: 'application/json',
  });
  return forwardJsonResponse(backendRes);
}

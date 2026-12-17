import { NextRequest, NextResponse } from 'next/server';
import { forwardJsonResponse, proxyToFastApi } from '@/lib/server-proxy';

export async function POST(request: NextRequest) {
  let bodyText = '';
  try {
    const body = await request.json();
    if (!body?.case_id) {
      return NextResponse.json({ detail: 'case_id is required' }, { status: 400 });
    }
    bodyText = JSON.stringify(body);
  } catch {
    return NextResponse.json({ detail: 'Invalid request payload' }, { status: 400 });
  }

  const backendRes = await proxyToFastApi('/reports/generate', {
    method: 'POST',
    body: bodyText,
    contentType: 'application/json',
  });
  return forwardJsonResponse(backendRes);
}

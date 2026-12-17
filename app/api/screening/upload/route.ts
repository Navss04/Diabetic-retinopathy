import { NextRequest, NextResponse } from 'next/server';
import { forwardJsonResponse, proxyToFastApi } from '@/lib/server-proxy';

export async function POST(request: NextRequest) {
  let formData: FormData;
  try {
    formData = await request.formData();
  } catch {
    return NextResponse.json({ detail: 'Invalid multipart form data' }, { status: 400 });
  }

  const backendRes = await proxyToFastApi('/screening/upload', {
    method: 'POST',
    body: formData,
  });
  return forwardJsonResponse(backendRes);
}

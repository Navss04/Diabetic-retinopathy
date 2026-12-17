import { NextRequest } from 'next/server';
import { forwardBinaryResponse, proxyToFastApi } from '@/lib/server-proxy';

export async function GET(
  _request: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const backendRes = await proxyToFastApi(
    `/reports/${encodeURIComponent(id)}/download`,
    { method: 'GET' }
  );
  return forwardBinaryResponse(backendRes);
}

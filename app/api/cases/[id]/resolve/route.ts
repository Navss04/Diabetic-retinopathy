import { NextRequest } from 'next/server';
import { forwardJsonResponse, proxyToFastApi } from '@/lib/server-proxy';

export async function PUT(
  _request: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const backendRes = await proxyToFastApi(
    `/cases/${encodeURIComponent(id)}/resolve`,
    { method: 'PUT' }
  );
  return forwardJsonResponse(backendRes);
}

import type {
  Case,
  CaseListResponse,
  CaseStatus,
  ClinicianReview,
  DRSeverity,
  EyeSide,
  Prediction,
  Report,
  ReportListResponse,
  User,
} from './types';

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    credentials: 'include',
    cache: 'no-store',
  });

  const text = await res.text();
  let body: Record<string, unknown> = {};
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = { detail: text };
    }
  }

  if (!res.ok) {
    const message =
      (typeof body.detail === 'string' && body.detail) ||
      (typeof body.error === 'string' && body.error) ||
      `Request failed (${res.status})`;
    throw new ApiError(res.status, message);
  }

  return body as T;
}

export const apiClient = {
  login(email: string, password: string): Promise<{ user: User }> {
    return requestJson<{ user: User }>('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
  },

  logout(): Promise<{ success: boolean }> {
    return requestJson<{ success: boolean }>('/api/auth/logout', {
      method: 'POST',
    });
  },

  getMe(): Promise<User> {
    return requestJson<User>('/api/auth/me');
  },

  listCases(params?: {
    page?: number;
    page_size?: number;
    status?: CaseStatus;
    eye_side?: EyeSide;
    grade?: DRSeverity;
    q?: string;
  }): Promise<CaseListResponse> {
    const qs = new URLSearchParams();
    if (params?.page) qs.set('page', String(params.page));
    if (params?.page_size) qs.set('page_size', String(params.page_size));
    if (params?.status) qs.set('status', params.status);
    if (params?.eye_side) qs.set('eye_side', params.eye_side);
    if (params?.grade) qs.set('grade', params.grade);
    if (params?.q) qs.set('q', params.q);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return requestJson<CaseListResponse>(`/api/cases${suffix}`);
  },

  getCase(caseId: string): Promise<Case> {
    return requestJson<Case>(`/api/cases/${encodeURIComponent(caseId)}`);
  },

  uploadScreening(formData: FormData): Promise<Case> {
    return requestJson<Case>('/api/screening/upload', {
      method: 'POST',
      body: formData,
    });
  },

  runPrediction(caseId: string, generateGradcam = true): Promise<Prediction> {
    return requestJson<Prediction>('/api/predict', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ case_id: caseId, generate_gradcam: generateGradcam }),
    });
  },

  submitReview(
    caseId: string,
    payload: {
      clinician_grade: DRSeverity;
      clinical_notes?: string;
      resolve_case?: boolean;
    }
  ): Promise<ClinicianReview> {
    return requestJson<ClinicianReview>(`/api/cases/${encodeURIComponent(caseId)}/review`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
  },

  resolveCase(caseId: string): Promise<Case> {
    return requestJson<Case>(`/api/cases/${encodeURIComponent(caseId)}/resolve`, {
      method: 'PUT',
    });
  },

  generateReport(caseId: string): Promise<Report> {
    return requestJson<Report>('/api/report/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ case_id: caseId }),
    });
  },

  listReports(params?: { page?: number; page_size?: number; case_id?: string }): Promise<ReportListResponse> {
    const qs = new URLSearchParams();
    if (params?.page) qs.set('page', String(params.page));
    if (params?.page_size) qs.set('page_size', String(params.page_size));
    if (params?.case_id) qs.set('case_id', params.case_id);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return requestJson<ReportListResponse>(`/api/report${suffix}`);
  },
};

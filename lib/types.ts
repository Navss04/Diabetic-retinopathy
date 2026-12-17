export type UserRole = 'doctor' | 'researcher' | 'admin';
export type CaseStatus = 'Pending' | 'In Progress' | 'Resolved';
export type GenderType = 'M' | 'F' | 'O';
export type EyeSide = 'OD' | 'OS' | 'Unknown';
export type DRSeverity = 'None' | 'Mild' | 'Moderate' | 'Severe' | 'Proliferative';

export const DR_GRADE_LABELS: Record<DRSeverity, string> = {
  None: 'No DR',
  Mild: 'Mild',
  Moderate: 'Moderate',
  Severe: 'Severe',
  Proliferative: 'Proliferative DR',
};

export function formatDRGrade(grade: DRSeverity): string {
  return DR_GRADE_LABELS[grade] || grade;
}

export interface User {
  id: string;
  email: string;
  name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export type OutputType = 'categorical' | 'ordinal_regression';

export interface Prediction {
  id: string;
  case_id: string;
  predicted_grade: DRSeverity;
  output_type?: OutputType;
  confidence: number;
  regression_score?: number | null;
  probabilities_json: Record<DRSeverity, number>;
  is_calibrated?: boolean;
  quality_score: number | null;
  is_gradable: boolean;
  has_gradcam: boolean;
  model_name: string;
  model_version: string;
  weights_sha256: string | null;
  inference_time_ms: number;
  created_at: string;
}

export interface ClinicianReview {
  id: string;
  case_id: string;
  reviewer_id: string;
  clinician_grade: DRSeverity;
  agrees_with_ai: boolean;
  clinical_notes: string | null;
  reviewed_at: string;
}

export interface Case {
  id: string;
  doctor_id: string;
  patient_identifier: string;
  patient_name: string;
  age: number;
  gender: GenderType;
  eye_side: EyeSide | null;
  status: CaseStatus;
  image_mime_type: string;
  image_sha256: string;
  created_at: string;
  resolved_at: string | null;
  latest_prediction: Prediction | null;
  clinician_review: ClinicianReview | null;
}

export interface CaseListResponse {
  items: Case[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface Report {
  id: string;
  case_id: string;
  prediction_id: string | null;
  generated_by: string;
  generated_at: string;
  download_url: string;
}

export interface ReportListResponse {
  items: Report[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ApiErrorBody {
  detail?: string;
  error?: string;
}

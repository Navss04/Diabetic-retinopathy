'use client';

import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  Activity,
  AlertCircle,
  ArrowLeft,
  BarChart3,
  CheckCircle2,
  ClipboardCheck,
  Download,
  FilePlus2,
  Info,
  Loader2,
  Play,
  Stethoscope,
} from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { apiClient, ApiError } from '@/lib/api-client';
import { Case, CaseStatus, DRSeverity, formatDRGrade } from '@/lib/types';
import { RetinalViewer } from '@/components/retinal-viewer';
import { PredictionChart } from '@/components/prediction-chart';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Textarea } from '@/components/ui/textarea';

const DR_GRADES: DRSeverity[] = ['None', 'Mild', 'Moderate', 'Severe', 'Proliferative'];

const genderLabels: Record<string, string> = {
  M: 'Male',
  F: 'Female',
  O: 'Other',
};

const severityColor: Record<DRSeverity, string> = {
  None: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  Mild: 'bg-amber-50 text-amber-700 border-amber-200',
  Moderate: 'bg-amber-100 text-amber-800 border-amber-300',
  Severe: 'bg-red-50 text-red-700 border-red-200',
  Proliferative: 'bg-red-100 text-red-800 border-red-300',
};

const statusColor: Record<CaseStatus, string> = {
  Pending: 'bg-slate-100 text-slate-700 border-slate-200',
  'In Progress': 'bg-blue-50 text-[#2563EB] border-blue-200',
  Resolved: 'bg-emerald-50 text-emerald-700 border-emerald-200',
};

function formatDateTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

export default function CaseDetailsPage({ params }: { params: Promise<{ id: string }> }) {
  const router = useRouter();
  const { user } = useAuth();
  const [id, setId] = useState('');
  const [caseData, setCaseData] = useState<Case | null>(null);
  const [loading, setLoading] = useState(true);
  const [predicting, setPredicting] = useState(false);
  const [generatingReport, setGeneratingReport] = useState(false);
  const [resolving, setResolving] = useState(false);
  const [savingReview, setSavingReview] = useState(false);
  const [modelUnavailableMsg, setModelUnavailableMsg] = useState('');
  const [lastReportId, setLastReportId] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  const [reviewGrade, setReviewGrade] = useState<DRSeverity>('None');
  const [reviewNotes, setReviewNotes] = useState('');

  useEffect(() => {
    params.then((p) => setId(p.id));
  }, [params]);

  const loadCase = useCallback(async (caseId: string) => {
    setLoading(true);
    setError('');
    try {
      const data = await apiClient.getCase(caseId);
      setCaseData(data);
      if (data.clinician_review) {
        setReviewGrade(data.clinician_review.clinician_grade);
        setReviewNotes(data.clinician_review.clinical_notes || '');
      } else if (data.latest_prediction) {
        setReviewGrade(data.latest_prediction.predicted_grade);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load case details');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (id) {
      loadCase(id);
    }
  }, [id, loadCase]);

  const canMutate = user?.role === 'doctor' || user?.role === 'admin';

  const handlePrediction = async () => {
    if (!caseData) return;

    setPredicting(true);
    setError('');
    setModelUnavailableMsg('');
    setSuccessMsg('');

    try {
      await apiClient.runPrediction(caseData.id, true);
      await loadCase(caseData.id);
      setSuccessMsg('AI inference completed.');
    } catch (err) {
      if (err instanceof ApiError && err.status === 503) {
        setModelUnavailableMsg(err.message);
      } else {
        setError(err instanceof ApiError ? err.message : 'Failed to run prediction');
      }
    } finally {
      setPredicting(false);
    }
  };

  const handleSubmitReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!caseData) return;

    setSavingReview(true);
    setError('');
    setSuccessMsg('');

    try {
      await apiClient.submitReview(caseData.id, {
        clinician_grade: reviewGrade,
        clinical_notes: reviewNotes.trim() || undefined,
      });
      await loadCase(caseData.id);
      setSuccessMsg('Clinician assessment saved.');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to save clinician review');
    } finally {
      setSavingReview(false);
    }
  };

  const handleGenerateReport = async () => {
    if (!caseData) return;

    setGeneratingReport(true);
    setError('');
    setSuccessMsg('');

    try {
      const report = await apiClient.generateReport(caseData.id);
      setLastReportId(report.id);
      setSuccessMsg('PDF report generated and ready for download.');
      window.location.href = `/api/report/${encodeURIComponent(report.id)}/download`;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to generate PDF report');
    } finally {
      setGeneratingReport(false);
    }
  };

  const handleResolve = async () => {
    if (!caseData) return;

    setResolving(true);
    setError('');
    setSuccessMsg('');

    try {
      const updated = await apiClient.resolveCase(caseData.id);
      setCaseData(updated);
      setSuccessMsg('Case marked as resolved.');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to resolve case');
    } finally {
      setResolving(false);
    }
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
        <div className="h-10 w-48 animate-pulse rounded-md bg-white border border-[#E2E8F0]" />
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="h-96 animate-pulse rounded-md bg-white border border-[#E2E8F0] lg:col-span-7" />
          <div className="h-96 animate-pulse rounded-md bg-white border border-[#E2E8F0] lg:col-span-5" />
        </div>
      </div>
    );
  }

  if (!caseData) {
    return (
      <div className="mx-auto max-w-4xl space-y-4 px-4 py-6 sm:px-6 lg:px-8">
        <Link href="/dashboard#cases">
          <Button variant="outline" size="sm" className="gap-2 border-[#E2E8F0] bg-white text-[#172B4D]">
            <ArrowLeft className="h-4 w-4" />
            Back to Cases
          </Button>
        </Link>
        <Alert variant="destructive" className="border-red-200 bg-red-50 text-red-800">
          <AlertCircle className="h-4 w-4" />
          <AlertDescription>{error || 'Case not found'}</AlertDescription>
        </Alert>
      </div>
    );
  }

  const pred = caseData.latest_prediction;
  const review = caseData.clinician_review;
  const originalUrl = `/api/cases/${encodeURIComponent(caseData.id)}/image`;
  const gradcamUrl = pred?.has_gradcam
    ? `/api/cases/${encodeURIComponent(caseData.id)}/gradcam`
    : null;

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      {/* Case Header */}
      <div className="flex flex-col gap-4 border-b border-[#E2E8F0] pb-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link href="/dashboard#cases">
            <Button
              variant="outline"
              size="sm"
              className="gap-2 border-[#E2E8F0] bg-white text-xs text-[#172B4D] hover:bg-[#F8FAFC]"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Cases
            </Button>
          </Link>

          <div className="flex flex-wrap items-center gap-2">
            {canMutate && !pred && (
              <Button
                size="sm"
                onClick={handlePrediction}
                disabled={predicting}
                className="gap-2 bg-[#2563EB] text-white hover:bg-[#1D4ED8]"
              >
                {predicting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
                {predicting ? 'Running Analysis...' : 'Run AI Analysis'}
              </Button>
            )}

            {canMutate && (
              <Button
                size="sm"
                variant="outline"
                onClick={handleGenerateReport}
                disabled={generatingReport}
                className="gap-2 border-[#E2E8F0] bg-white text-[#172B4D] hover:bg-[#F8FAFC]"
              >
                {generatingReport ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Download className="h-4 w-4" />
                )}
                {generatingReport ? 'Generating PDF...' : 'Generate & Download PDF'}
              </Button>
            )}

            {lastReportId && (
              <a href={`/api/report/${encodeURIComponent(lastReportId)}/download`}>
                <Button
                  size="sm"
                  variant="ghost"
                  className="gap-1.5 text-xs text-[#2563EB] hover:bg-[#EFF6FF]"
                >
                  <Download className="h-3.5 w-3.5" />
                  Re-download Latest PDF
                </Button>
              </a>
            )}

            {canMutate && caseData.status !== 'Resolved' && (
              <Button
                size="sm"
                onClick={handleResolve}
                disabled={resolving}
                className="gap-2 bg-emerald-600 text-white hover:bg-emerald-700"
              >
                {resolving ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <CheckCircle2 className="h-4 w-4" />
                )}
                {resolving ? 'Resolving...' : 'Mark as Resolved'}
              </Button>
            )}
          </div>
        </div>

        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-xl font-semibold tracking-tight text-[#172B4D]">
                {caseData.patient_name}
              </h2>
              <Badge variant="outline" className={statusColor[caseData.status]}>
                {caseData.status}
              </Badge>
            </div>
            <p className="mt-1 text-xs text-[#64748B] break-all">
              Study ID: <span className="font-medium text-[#172B4D]">{caseData.patient_identifier}</span>
              {' · '}
              Case ID: <span className="font-mono">{caseData.id}</span>
              {' · '}
              Screened {formatDateTime(caseData.created_at)}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {pred ? (
              <Badge variant="outline" className={severityColor[pred.predicted_grade]}>
                AI: {formatDRGrade(pred.predicted_grade)}
              </Badge>
            ) : (
              <Badge variant="outline" className="border-[#E2E8F0] bg-white text-[#64748B]">
                AI: Pending
              </Badge>
            )}
            {review ? (
              <Badge variant="outline" className="border-teal-200 bg-teal-50 text-teal-800">
                Clinician: {formatDRGrade(review.clinician_grade)}
              </Badge>
            ) : (
              <Badge variant="outline" className="border-amber-200 bg-amber-50 text-amber-800">
                Awaiting Clinician Review
              </Badge>
            )}
          </div>
        </div>
      </div>

      {error && (
        <Alert variant="destructive" className="border-red-200 bg-red-50 text-red-800">
          <AlertCircle className="h-4 w-4" />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {modelUnavailableMsg && (
        <Alert className="border-amber-200 bg-amber-50 text-amber-900">
          <AlertCircle className="h-4 w-4 text-amber-600" />
          <AlertDescription>
            <strong>Model Unavailable:</strong> {modelUnavailableMsg}
          </AlertDescription>
        </Alert>
      )}

      {successMsg && (
        <Alert className="border-emerald-200 bg-emerald-50 text-emerald-800">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          <AlertDescription>{successMsg}</AlertDescription>
        </Alert>
      )}

      {/* Primary Two-Column Layout: Retinal Viewer + Case Metadata */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Retinal Image & Grad-CAM Viewer */}
        <Card className="border-[#E2E8F0] bg-white shadow-none lg:col-span-8">
          <CardHeader className="pb-3">
            <CardTitle className="text-base font-semibold text-[#172B4D]">
              Retinal Fundus Viewer
            </CardTitle>
            <CardDescription className="text-xs text-[#64748B]">
              Original fundus image and Grad-CAM overlay retrieved from private storage
            </CardDescription>
          </CardHeader>
          <CardContent>
            <RetinalViewer
              originalUrl={originalUrl}
              gradcamUrl={gradcamUrl}
              hasGradcam={Boolean(pred?.has_gradcam)}
              patientName={caseData.patient_name}
            />
          </CardContent>
        </Card>

        {/* Case Information & Timeline */}
        <div className="space-y-6 lg:col-span-4">
          <Card className="border-[#E2E8F0] bg-white shadow-none">
            <CardHeader className="pb-3">
              <CardTitle className="text-base font-semibold text-[#172B4D]">
                Case Information
              </CardTitle>
              <CardDescription className="text-xs text-[#64748B]">
                Patient metadata and storage audit fields
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <p className="text-xs text-[#64748B]">Age</p>
                  <p className="font-medium text-[#172B4D]">{caseData.age}</p>
                </div>
                <div>
                  <p className="text-xs text-[#64748B]">Gender</p>
                  <p className="font-medium text-[#172B4D]">
                    {genderLabels[caseData.gender] || caseData.gender}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-[#64748B]">Eye Side</p>
                  <p className="font-medium text-[#172B4D]">{caseData.eye_side || 'Unknown'}</p>
                </div>
                <div>
                  <p className="text-xs text-[#64748B]">Review Status</p>
                  <p className="font-medium text-[#172B4D]">
                    {review ? 'Reviewed' : 'Awaiting Review'}
                  </p>
                </div>
              </div>

              <div className="border-t border-[#E2E8F0] pt-3 space-y-2 text-xs">
                <div className="flex justify-between gap-2">
                  <span className="text-[#64748B]">Screening Date</span>
                  <span className="font-medium text-[#172B4D]">
                    {formatDateTime(caseData.created_at)}
                  </span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-[#64748B]">Image Format</span>
                  <span className="font-medium text-[#172B4D]">{caseData.image_mime_type}</span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-[#64748B]">Image SHA-256</span>
                  <span className="font-mono text-[#172B4D]">
                    {caseData.image_sha256.slice(0, 12)}...
                  </span>
                </div>
                {caseData.resolved_at && (
                  <div className="flex justify-between gap-2">
                    <span className="text-[#64748B]">Resolved At</span>
                    <span className="font-medium text-[#172B4D]">
                      {formatDateTime(caseData.resolved_at)}
                    </span>
                  </div>
                )}
              </div>
            </CardContent>
          </Card>

          <Card className="border-[#E2E8F0] bg-white shadow-none">
            <CardHeader className="pb-3">
              <CardTitle className="text-base font-semibold text-[#172B4D]">
                Audit & Case Timeline
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <TimelineItem
                label="Case Created"
                date={caseData.created_at}
                icon={<FilePlus2 className="h-4 w-4 text-[#2563EB]" />}
              />
              {pred && (
                <TimelineItem
                  label="AI Analysis Completed"
                  date={pred.created_at}
                  icon={<Activity className="h-4 w-4 text-[#2563EB]" />}
                />
              )}
              {review && (
                <TimelineItem
                  label="Clinician Review Recorded"
                  date={review.reviewed_at}
                  icon={<Stethoscope className="h-4 w-4 text-teal-600" />}
                />
              )}
              {caseData.status === 'Resolved' && caseData.resolved_at && (
                <TimelineItem
                  label="Case Resolved"
                  date={caseData.resolved_at}
                  icon={<CheckCircle2 className="h-4 w-4 text-emerald-600" />}
                />
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      {/* AI-Generated Prediction Section */}
      <Card className="border-[#E2E8F0] bg-white shadow-none">
        <CardHeader className="pb-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-base font-semibold text-[#172B4D]">
                <BarChart3 className="h-4 w-4 text-[#2563EB]" />
                AI-Generated Prediction (Research & Decision Support)
              </CardTitle>
              <CardDescription className="text-xs text-[#64748B]">
                Automated model output — kept separate from clinician-confirmed assessment
              </CardDescription>
            </div>
            <Badge variant="outline" className="border-[#E2E8F0] bg-[#F8FAFC] text-xs text-[#64748B]">
              AI-Generated · Not a Clinical Diagnosis
            </Badge>
          </div>
        </CardHeader>

        <CardContent className="space-y-5">
          {pred ? (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-1.5">
                  <p className="text-xs font-medium text-[#64748B]">Predicted DR Grade</p>
                  <div className="flex items-center gap-2">
                    <Badge variant="outline" className={`text-sm px-2.5 py-0.5 ${severityColor[pred.predicted_grade]}`}>
                      {formatDRGrade(pred.predicted_grade)}
                    </Badge>
                    <span className="text-xs text-[#64748B]">({pred.predicted_grade})</span>
                  </div>
                </div>

                <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-1">
                  <p className="text-xs font-medium text-[#64748B]">
                    {pred.output_type === 'ordinal_regression'
                      ? 'Ordinal Regression Score'
                      : `Top-Class Score (${pred.is_calibrated ? 'Calibrated' : 'Raw Softmax'})`}
                  </p>
                  <p className="text-2xl font-semibold tracking-tight text-[#2563EB]">
                    {pred.output_type === 'ordinal_regression' &&
                    pred.regression_score !== null &&
                    pred.regression_score !== undefined
                      ? `${pred.regression_score.toFixed(3)} / 4.0`
                      : `${(pred.confidence * 100).toFixed(1)}%`}
                  </p>
                </div>

                <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-1.5">
                  <p className="text-xs font-medium text-[#64748B]">Image Quality (Heuristic)</p>
                  <div className="flex items-center gap-2">
                    <Badge
                      variant="outline"
                      className={
                        pred.is_gradable
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                          : 'border-red-200 bg-red-50 text-red-700'
                      }
                    >
                      {pred.is_gradable ? 'Gradable' : 'Low Quality'}
                    </Badge>
                    {pred.quality_score !== null && (
                      <span className="text-xs text-[#64748B]">
                        Score: {pred.quality_score.toFixed(2)}
                      </span>
                    )}
                  </div>
                </div>
              </div>

              <PredictionChart prediction={pred} />
            </>
          ) : (
            <div className="flex flex-col items-center justify-center rounded-md border border-dashed border-[#E2E8F0] bg-[#F8FAFC] py-10 px-4 text-center">
              <Info className="mb-2 h-6 w-6 text-[#64748B]" />
              <p className="text-sm font-medium text-[#172B4D]">No AI prediction recorded yet</p>
              <p className="mt-1 text-xs text-[#64748B]">
                Run AI Analysis above to generate an ordinal severity score and Grad-CAM overlay.
              </p>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Clinician Assessment (Visually Separate Section) */}
      <Card className="border-[#E2E8F0] bg-white shadow-none">
        <CardHeader className="pb-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-base font-semibold text-[#172B4D]">
                <ClipboardCheck className="h-4 w-4 text-teal-600" />
                Clinician Assessment
              </CardTitle>
              <CardDescription className="text-xs text-[#64748B]">
                Independent clinician-confirmed grading and notes (AI prediction remains preserved)
              </CardDescription>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {review ? (
                <Badge variant="outline" className="border-emerald-200 bg-emerald-50 text-emerald-700">
                  Reviewed
                </Badge>
              ) : (
                <Badge variant="outline" className="border-amber-200 bg-amber-50 text-amber-800">
                  Awaiting Review
                </Badge>
              )}
              {review && pred && (
                <Badge variant="outline" className="border-[#E2E8F0] bg-[#F8FAFC] text-[#172B4D]">
                  {review.agrees_with_ai ? 'Agrees with AI' : 'Differs from AI'}
                </Badge>
              )}
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-5">
          {review && (
            <div className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-sm font-medium text-[#172B4D]">
                  <span>Confirmed Grade:</span>
                  <Badge variant="outline" className={severityColor[review.clinician_grade]}>
                    {formatDRGrade(review.clinician_grade)}
                  </Badge>
                </div>
                <span className="text-xs text-[#64748B]">
                  Reviewed {formatDateTime(review.reviewed_at)}
                </span>
              </div>
              {review.clinical_notes && (
                <p className="text-sm text-[#172B4D]">{review.clinical_notes}</p>
              )}
            </div>
          )}

          {canMutate && (
            <form onSubmit={handleSubmitReview} className="space-y-4">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <label htmlFor="clinician_grade" className="text-xs font-medium text-[#172B4D]">
                    Clinician Grade
                  </label>
                  <select
                    id="clinician_grade"
                    value={reviewGrade}
                    onChange={(e) => setReviewGrade(e.target.value as DRSeverity)}
                    disabled={savingReview}
                    className="h-9 w-full rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3 text-sm text-[#172B4D] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/30"
                  >
                    {DR_GRADES.map((g) => (
                      <option key={g} value={g}>
                        {formatDRGrade(g)}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1.5 sm:col-span-2">
                  <label htmlFor="clinical_notes" className="text-xs font-medium text-[#172B4D]">
                    Clinical Notes
                  </label>
                  <Textarea
                    id="clinical_notes"
                    value={reviewNotes}
                    onChange={(e) => setReviewNotes(e.target.value)}
                    disabled={savingReview}
                    placeholder="Enter independent clinical observations..."
                    rows={3}
                    className="border-[#E2E8F0] bg-[#F8FAFC] text-sm text-[#172B4D] placeholder:text-[#64748B]"
                  />
                </div>
              </div>

              <Button
                type="submit"
                disabled={savingReview}
                className="bg-[#2563EB] text-white hover:bg-[#1D4ED8]"
              >
                {savingReview && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                {review ? 'Update Assessment' : 'Save Assessment'}
              </Button>
            </form>
          )}
        </CardContent>
      </Card>

      {/* Research Disclaimer */}
      <footer className="border-t border-[#E2E8F0] pt-4 pb-2 text-center">
        <p className="text-xs text-[#64748B]">
          Research Use Only. This system is not a clinically validated diagnostic tool. AI-generated
          outputs must not be used as a substitute for professional medical judgment.
        </p>
      </footer>
    </div>
  );
}

function TimelineItem({
  label,
  date,
  icon,
}: {
  label: string;
  date?: string;
  icon: React.ReactNode;
}) {
  return (
    <div className="flex items-start gap-3">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border border-[#E2E8F0] bg-[#F8FAFC]">
        {icon}
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-[#172B4D]">{label}</p>
        {date && <p className="text-xs text-[#64748B]">{formatDateTime(date)}</p>}
      </div>
    </div>
  );
}

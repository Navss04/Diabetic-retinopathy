'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  AlertCircle,
  ArrowUpDown,
  Calendar,
  Download,
  ExternalLink,
  FileText,
  FolderKanban,
  Loader2,
  RefreshCw,
  Search,
} from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { apiClient, ApiError } from '@/lib/api-client';
import { Case, DRSeverity, formatDRGrade, Report } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Alert, AlertDescription } from '@/components/ui/alert';

const severityBadgeStyles: Record<DRSeverity, string> = {
  None: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  Mild: 'bg-amber-50 text-amber-700 border-amber-200',
  Moderate: 'bg-amber-100 text-amber-800 border-amber-300',
  Severe: 'bg-red-50 text-red-700 border-red-200',
  Proliferative: 'bg-red-100 text-red-800 border-red-300',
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

function formatShortDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

export default function ReportsPage() {
  const { user } = useAuth();
  const [reports, setReports] = useState<Report[]>([]);
  const [totalReports, setTotalReports] = useState<number>(0);
  const [casesById, setCasesById] = useState<Record<string, Case>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [downloadError, setDownloadError] = useState('');
  const [downloadingId, setDownloadingId] = useState<string | null>(null);

  const [searchTerm, setSearchTerm] = useState('');
  const [reviewFilter, setReviewFilter] = useState<'all' | 'reviewed' | 'pending'>('all');
  const [sortOrder, setSortOrder] = useState<'newest' | 'oldest'>('newest');

  const loadData = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    setError('');
    try {
      const [reportsRes, casesRes] = await Promise.all([
        apiClient.listReports({ page: 1, page_size: 100 }),
        apiClient.listCases({ page: 1, page_size: 100 }),
      ]);
      setReports(reportsRes.items);
      setTotalReports(reportsRes.total);
      const map: Record<string, Case> = {};
      for (const c of casesRes.items) {
        map[c.id] = c;
      }
      setCasesById(map);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load reports');
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const stats = useMemo(() => {
    const sevenDaysAgo = Date.now() - 7 * 24 * 60 * 60 * 1000;
    const uniqueCaseIds = new Set(reports.map((r) => r.case_id));
    const recentCount = reports.filter(
      (r) => new Date(r.generated_at).getTime() >= sevenDaysAgo
    ).length;

    return {
      total: totalReports || reports.length,
      uniqueCases: uniqueCaseIds.size,
      recent: recentCount,
    };
  }, [reports, totalReports]);

  const filteredReports = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();
    const list = reports.filter((r) => {
      const linkedCase = casesById[r.case_id];
      const matchesSearch =
        !query ||
        r.id.toLowerCase().includes(query) ||
        r.case_id.toLowerCase().includes(query) ||
        (linkedCase?.patient_identifier.toLowerCase().includes(query) ?? false) ||
        (linkedCase?.patient_name.toLowerCase().includes(query) ?? false);

      if (!matchesSearch) return false;
      if (reviewFilter === 'reviewed') return Boolean(linkedCase?.clinician_review);
      if (reviewFilter === 'pending') return linkedCase ? !linkedCase.clinician_review : false;
      return true;
    });

    return [...list].sort((a, b) => {
      const ta = new Date(a.generated_at).getTime();
      const tb = new Date(b.generated_at).getTime();
      return sortOrder === 'newest' ? tb - ta : ta - tb;
    });
  }, [reports, casesById, searchTerm, reviewFilter, sortOrder]);

  const handleDownload = async (report: Report) => {
    if (downloadingId) return;
    setDownloadingId(report.id);
    setDownloadError('');

    try {
      const res = await fetch(`/api/report/${encodeURIComponent(report.id)}/download`, {
        credentials: 'include',
      });
      if (!res.ok) {
        let message = `Failed to download PDF report (${res.status})`;
        try {
          const body = (await res.json()) as { detail?: string };
          if (body?.detail) message = body.detail;
        } catch {
          // Ignore non-JSON body
        }
        throw new Error(message);
      }

      const blob = await res.blob();
      const disposition = res.headers.get('content-disposition') || '';
      const match = disposition.match(/filename="?([^"]+)"?/i);
      const filename = match?.[1] || `DR_Report_${report.case_id}.pdf`;

      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setDownloadError(
        err instanceof Error ? err.message : 'Unable to download PDF report. Please try again.'
      );
    } finally {
      setDownloadingId(null);
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-[#172B4D]">Reports</h2>
          <p className="mt-1 text-sm text-[#64748B]">
            Access and manage generated diabetic retinopathy screening reports.
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={loadData}
          disabled={loading}
          className="w-fit gap-2 border-[#E2E8F0] bg-white text-[#172B4D] hover:bg-[#F8FAFC]"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </Button>
      </div>

      {error && (
        <Alert variant="destructive" className="border-red-200 bg-red-50 text-red-800">
          <AlertCircle className="h-4 w-4" />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {downloadError && (
        <Alert variant="destructive" className="border-red-200 bg-red-50 text-red-800">
          <AlertCircle className="h-4 w-4" />
          <AlertDescription>{downloadError}</AlertDescription>
        </Alert>
      )}

      {/* Summary Cards (Real API Metrics Only) */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <SummaryCard
          title="Total Generated Reports"
          value={stats.total}
          subtitle="Stored in private storage"
          icon={<FileText className="h-4 w-4 text-[#2563EB]" />}
          loading={loading}
        />
        <SummaryCard
          title="Cases with Reports"
          value={stats.uniqueCases}
          subtitle="Distinct screening cases"
          icon={<FolderKanban className="h-4 w-4 text-[#2563EB]" />}
          loading={loading}
        />
        <SummaryCard
          title="Recent Reports"
          value={stats.recent}
          subtitle="Generated in last 7 days"
          icon={<Calendar className="h-4 w-4 text-emerald-600" />}
          loading={loading}
        />
      </div>

      {/* Reports Listing Card */}
      <Card className="border-[#E2E8F0] bg-white shadow-none">
        <CardHeader className="pb-4">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <CardTitle className="text-base font-semibold text-[#172B4D]">
                Generated PDF Reports
              </CardTitle>
              <CardDescription className="text-xs text-[#64748B]">
                Reports are generated on demand from case details and downloaded securely
              </CardDescription>
            </div>

            {/* Search, Filter & Sort */}
            <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center">
              <div className="relative w-full sm:w-56">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]" />
                <Input
                  placeholder="Search by case ID or patient..."
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  className="border-[#E2E8F0] bg-[#F8FAFC] pl-9 text-sm text-[#172B4D] placeholder:text-[#64748B]"
                />
              </div>

              <select
                aria-label="Filter by clinician review status"
                value={reviewFilter}
                onChange={(e) =>
                  setReviewFilter(e.target.value as 'all' | 'reviewed' | 'pending')
                }
                className="h-9 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3 text-xs text-[#172B4D] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/30"
              >
                <option value="all">All Review Statuses</option>
                <option value="reviewed">Reviewed</option>
                <option value="pending">Pending Review</option>
              </select>

              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setSortOrder((s) => (s === 'newest' ? 'oldest' : 'newest'))}
                className="gap-1.5 border-[#E2E8F0] bg-[#F8FAFC] text-xs text-[#172B4D]"
              >
                <ArrowUpDown className="h-3.5 w-3.5" />
                {sortOrder === 'newest' ? 'Newest First' : 'Oldest First'}
              </Button>
            </div>
          </div>
        </CardHeader>

        <CardContent>
          {loading ? (
            <div className="space-y-3 py-2">
              {[1, 2, 3].map((row) => (
                <div
                  key={row}
                  className="h-14 w-full animate-pulse rounded-md border border-[#E2E8F0] bg-[#F8FAFC]"
                />
              ))}
            </div>
          ) : filteredReports.length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-md border border-dashed border-[#E2E8F0] bg-[#F8FAFC] py-12 px-4 text-center">
              <FileText className="mb-2 h-7 w-7 text-[#64748B]" />
              <p className="text-sm font-medium text-[#172B4D]">
                {reports.length === 0 ? 'No reports generated yet' : 'No matching reports'}
              </p>
              <p className="mt-1 text-xs text-[#64748B]">
                {reports.length === 0
                  ? 'Open a screening case and click Generate & Download PDF to create a report.'
                  : 'Try adjusting your search query or review filter.'}
              </p>
            </div>
          ) : (
            <>
              {/* Desktop / Tablet Table */}
              <div className="hidden md:block overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-[#E2E8F0] text-xs font-medium uppercase tracking-wider text-[#64748B]">
                      <th className="py-3 pr-4">Report ID</th>
                      <th className="py-3 px-4">Case / Patient</th>
                      <th className="py-3 px-4">Screening Date</th>
                      <th className="py-3 px-4">Generated</th>
                      <th className="py-3 px-4">Predicted Grade</th>
                      <th className="py-3 px-4">Clinician Review</th>
                      <th className="py-3 pl-4 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0]">
                    {filteredReports.map((report) => {
                      const linkedCase = casesById[report.case_id];
                      const pred = linkedCase?.latest_prediction;
                      const review = linkedCase?.clinician_review;
                      const isDownloading = downloadingId === report.id;

                      return (
                        <tr key={report.id} className="hover:bg-[#F8FAFC] transition-colors">
                          <td className="py-3.5 pr-4 font-mono text-xs text-[#172B4D]">
                            {report.id.slice(0, 8)}
                          </td>
                          <td className="py-3.5 px-4">
                            {linkedCase ? (
                              <div>
                                <p className="font-medium text-[#172B4D]">
                                  {linkedCase.patient_name}
                                </p>
                                <p className="text-xs text-[#64748B]">
                                  {linkedCase.patient_identifier} ·{' '}
                                  <span className="font-mono">{report.case_id.slice(0, 8)}</span>
                                </p>
                              </div>
                            ) : (
                              <span className="font-mono text-xs text-[#64748B]">
                                {report.case_id.slice(0, 8)}
                              </span>
                            )}
                          </td>
                          <td className="py-3.5 px-4 text-xs text-[#64748B]">
                            {linkedCase ? formatShortDate(linkedCase.created_at) : '—'}
                          </td>
                          <td className="py-3.5 px-4 text-xs text-[#64748B]">
                            {formatDateTime(report.generated_at)}
                          </td>
                          <td className="py-3.5 px-4">
                            {pred ? (
                              <Badge
                                variant="outline"
                                className={severityBadgeStyles[pred.predicted_grade]}
                              >
                                {formatDRGrade(pred.predicted_grade)}
                              </Badge>
                            ) : (
                              <span className="text-xs text-[#64748B]">—</span>
                            )}
                          </td>
                          <td className="py-3.5 px-4">
                            {review ? (
                              <span className="text-xs font-medium text-emerald-700">
                                Reviewed ({formatDRGrade(review.clinician_grade)})
                              </span>
                            ) : linkedCase ? (
                              <span className="text-xs text-[#64748B]">Pending Review</span>
                            ) : (
                              <span className="text-xs text-[#64748B]">—</span>
                            )}
                          </td>
                          <td className="py-3.5 pl-4 text-right">
                            <div className="inline-flex items-center gap-2">
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                disabled={Boolean(downloadingId)}
                                onClick={() => handleDownload(report)}
                                className="h-8 gap-1.5 border-[#E2E8F0] bg-white text-xs text-[#172B4D] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                              >
                                {isDownloading ? (
                                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                ) : (
                                  <Download className="h-3.5 w-3.5" />
                                )}
                                {isDownloading ? 'Downloading...' : 'Download PDF'}
                              </Button>
                              <Link href={`/cases/${report.case_id}`}>
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  className="h-8 gap-1 px-2.5 text-xs text-[#64748B] hover:text-[#172B4D]"
                                >
                                  Case
                                  <ExternalLink className="h-3 w-3" />
                                </Button>
                              </Link>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* Mobile Cards (375px-safe) */}
              <div className="space-y-3 md:hidden">
                {filteredReports.map((report) => {
                  const linkedCase = casesById[report.case_id];
                  const pred = linkedCase?.latest_prediction;
                  const review = linkedCase?.clinician_review;
                  const isDownloading = downloadingId === report.id;

                  return (
                    <div
                      key={report.id}
                      className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-3"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="font-mono text-xs font-semibold text-[#172B4D]">
                            Report {report.id.slice(0, 8)}
                          </p>
                          <p className="truncate text-sm font-medium text-[#172B4D] mt-0.5">
                            {linkedCase ? linkedCase.patient_name : `Case ${report.case_id.slice(0, 8)}`}
                          </p>
                          <p className="text-xs text-[#64748B]">
                            {linkedCase ? `${linkedCase.patient_identifier} · ` : ''}
                            Generated {formatDateTime(report.generated_at)}
                          </p>
                        </div>
                        {pred && (
                          <Badge
                            variant="outline"
                            className={severityBadgeStyles[pred.predicted_grade]}
                          >
                            {formatDRGrade(pred.predicted_grade)}
                          </Badge>
                        )}
                      </div>

                      <div className="flex items-center justify-between border-t border-[#E2E8F0] pt-3 gap-2">
                        <span className="text-xs text-[#64748B]">
                          {review
                            ? `Reviewed (${formatDRGrade(review.clinician_grade)})`
                            : 'Pending Review'}
                        </span>
                        <div className="flex items-center gap-2">
                          <Link href={`/cases/${report.case_id}`}>
                            <Button
                              variant="outline"
                              size="sm"
                              className="h-8 border-[#E2E8F0] bg-white text-xs text-[#172B4D]"
                            >
                              Case
                            </Button>
                          </Link>
                          <Button
                            type="button"
                            size="sm"
                            disabled={Boolean(downloadingId)}
                            onClick={() => handleDownload(report)}
                            className="h-8 gap-1.5 bg-[#2563EB] text-xs text-white hover:bg-[#1D4ED8]"
                          >
                            {isDownloading ? (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            ) : (
                              <Download className="h-3.5 w-3.5" />
                            )}
                            Download
                          </Button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </>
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

function SummaryCard({
  title,
  value,
  subtitle,
  icon,
  loading,
}: {
  title: string;
  value: number;
  subtitle: string;
  icon: React.ReactNode;
  loading: boolean;
}) {
  return (
    <Card className="border-[#E2E8F0] bg-white shadow-none">
      <CardContent className="p-5">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-xs font-medium text-[#64748B]">{title}</p>
            {loading ? (
              <div className="mt-2 h-7 w-14 animate-pulse rounded bg-[#F8FAFC]" />
            ) : (
              <p className="mt-1.5 text-2xl font-semibold tracking-tight text-[#172B4D]">
                {value}
              </p>
            )}
            <p className="mt-1 text-xs text-[#64748B]">{subtitle}</p>
          </div>
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md border border-[#E2E8F0] bg-[#F8FAFC]">
            {icon}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

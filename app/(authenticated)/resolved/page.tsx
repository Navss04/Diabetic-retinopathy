'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  AlertCircle,
  ArrowUpDown,
  Calendar,
  CheckCircle2,
  RefreshCw,
  Search,
  Stethoscope,
} from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { apiClient, ApiError } from '@/lib/api-client';
import { Case, CaseStatus, DRSeverity, formatDRGrade } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Alert, AlertDescription } from '@/components/ui/alert';

const SEVERITY_OPTIONS: DRSeverity[] = ['None', 'Mild', 'Moderate', 'Severe', 'Proliferative'];

const severityBadgeStyles: Record<DRSeverity, string> = {
  None: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  Mild: 'bg-amber-50 text-amber-700 border-amber-200',
  Moderate: 'bg-amber-100 text-amber-800 border-amber-300',
  Severe: 'bg-red-50 text-red-700 border-red-200',
  Proliferative: 'bg-red-100 text-red-800 border-red-300',
};

const statusBadgeStyles: Record<CaseStatus, string> = {
  Pending: 'bg-slate-100 text-slate-700 border-slate-200',
  'In Progress': 'bg-blue-50 text-[#2563EB] border-blue-200',
  Resolved: 'bg-emerald-50 text-emerald-700 border-emerald-200',
};

function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

export default function ResolvedPage() {
  const { user } = useAuth();
  const [cases, setCases] = useState<Case[]>([]);
  const [totalResolved, setTotalResolved] = useState<number>(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [searchTerm, setSearchTerm] = useState('');
  const [gradeFilter, setGradeFilter] = useState<'all' | DRSeverity>('all');
  const [reviewFilter, setReviewFilter] = useState<'all' | 'reviewed' | 'pending'>('all');
  const [sortBy, setSortBy] = useState<'resolved_desc' | 'screening_desc'>('resolved_desc');

  const loadResolved = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    setError('');
    try {
      const res = await apiClient.listCases({ status: 'Resolved', page: 1, page_size: 100 });
      setCases(res.items);
      setTotalResolved(res.total);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load resolved cases');
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    loadResolved();
  }, [loadResolved]);

  const stats = useMemo(() => {
    const sevenDaysAgo = Date.now() - 7 * 24 * 60 * 60 * 1000;
    return {
      total: totalResolved || cases.length,
      withReviews: cases.filter((c) => Boolean(c.clinician_review)).length,
      recentResolved: cases.filter(
        (c) => new Date(c.resolved_at || c.created_at).getTime() >= sevenDaysAgo
      ).length,
    };
  }, [cases, totalResolved]);

  const filteredCases = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();
    const list = cases.filter((c) => {
      const matchesSearch =
        !query ||
        c.id.toLowerCase().includes(query) ||
        c.patient_name.toLowerCase().includes(query) ||
        c.patient_identifier.toLowerCase().includes(query);

      if (!matchesSearch) return false;
      if (gradeFilter !== 'all' && c.latest_prediction?.predicted_grade !== gradeFilter) {
        return false;
      }
      if (reviewFilter === 'reviewed' && !c.clinician_review) return false;
      if (reviewFilter === 'pending' && c.clinician_review) return false;
      return true;
    });

    return [...list].sort((a, b) => {
      const ta =
        sortBy === 'resolved_desc'
          ? new Date(a.resolved_at || a.created_at).getTime()
          : new Date(a.created_at).getTime();
      const tb =
        sortBy === 'resolved_desc'
          ? new Date(b.resolved_at || b.created_at).getTime()
          : new Date(b.created_at).getTime();
      return tb - ta;
    });
  }, [cases, searchTerm, gradeFilter, reviewFilter, sortBy]);

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-[#172B4D]">Resolved Cases</h2>
          <p className="mt-1 text-sm text-[#64748B]">
            Review and manage completed diabetic retinopathy screening cases.
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={loadResolved}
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

      {/* Summary Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <SummaryCard
          title="Total Resolved Cases"
          value={stats.total}
          subtitle="Completed screening workflow"
          icon={<CheckCircle2 className="h-4 w-4 text-emerald-600" />}
          loading={loading}
        />
        <SummaryCard
          title="Cases with Clinician Reviews"
          value={stats.withReviews}
          subtitle="Independent clinician grading recorded"
          icon={<Stethoscope className="h-4 w-4 text-[#2563EB]" />}
          loading={loading}
        />
        <SummaryCard
          title="Recently Resolved Cases"
          value={stats.recentResolved}
          subtitle="Resolved in last 7 days"
          icon={<Calendar className="h-4 w-4 text-[#2563EB]" />}
          loading={loading}
        />
      </div>

      {/* Resolved Cases Table Card */}
      <Card className="border-[#E2E8F0] bg-white shadow-none">
        <CardHeader className="pb-4">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <CardTitle className="text-base font-semibold text-[#172B4D]">
                Completed Cases
              </CardTitle>
              <CardDescription className="text-xs text-[#64748B]">
                AI-predicted grades and clinician-confirmed grades are displayed separately
              </CardDescription>
            </div>

            {/* Search, Filters & Sort */}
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
                aria-label="Filter by AI-predicted DR grade"
                value={gradeFilter}
                onChange={(e) => setGradeFilter(e.target.value as 'all' | DRSeverity)}
                className="h-9 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-3 text-xs text-[#172B4D] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/30"
              >
                <option value="all">All Predicted Grades</option>
                {SEVERITY_OPTIONS.map((g) => (
                  <option key={g} value={g}>
                    {formatDRGrade(g)}
                  </option>
                ))}
              </select>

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
                onClick={() =>
                  setSortBy((s) => (s === 'resolved_desc' ? 'screening_desc' : 'resolved_desc'))
                }
                className="gap-1.5 border-[#E2E8F0] bg-[#F8FAFC] text-xs text-[#172B4D]"
              >
                <ArrowUpDown className="h-3.5 w-3.5" />
                {sortBy === 'resolved_desc' ? 'Sort: Resolution Date' : 'Sort: Screening Date'}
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
          ) : filteredCases.length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-md border border-dashed border-[#E2E8F0] bg-[#F8FAFC] py-12 px-4 text-center">
              <CheckCircle2 className="mb-2 h-7 w-7 text-[#64748B]" />
              <p className="text-sm font-medium text-[#172B4D]">
                {cases.length === 0 ? 'No resolved cases yet' : 'No matching resolved cases'}
              </p>
              <p className="mt-1 text-xs text-[#64748B]">
                {cases.length === 0
                  ? 'Mark a reviewed case as resolved on its details page to see it here.'
                  : 'Try adjusting your search query or filters.'}
              </p>
            </div>
          ) : (
            <>
              {/* Desktop / Tablet Table */}
              <div className="hidden md:block overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-[#E2E8F0] text-xs font-medium uppercase tracking-wider text-[#64748B]">
                      <th className="py-3 pr-4">Case ID</th>
                      <th className="py-3 px-4">Patient / Identifier</th>
                      <th className="py-3 px-4">Screening Date</th>
                      <th className="py-3 px-4">Resolved Date</th>
                      <th className="py-3 px-4">AI-Predicted Grade</th>
                      <th className="py-3 px-4">Clinician-Confirmed</th>
                      <th className="py-3 px-4">Status</th>
                      <th className="py-3 pl-4 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E2E8F0]">
                    {filteredCases.map((c) => {
                      const pred = c.latest_prediction;
                      const review = c.clinician_review;

                      return (
                        <tr key={c.id} className="hover:bg-[#F8FAFC] transition-colors">
                          <td className="py-3.5 pr-4 font-mono text-xs text-[#64748B]">
                            {c.id.slice(0, 8)}
                          </td>
                          <td className="py-3.5 px-4">
                            <p className="font-medium text-[#172B4D]">{c.patient_name}</p>
                            <p className="text-xs text-[#64748B]">{c.patient_identifier}</p>
                          </td>
                          <td className="py-3.5 px-4 text-xs text-[#64748B]">
                            {formatShortDate(c.created_at)}
                          </td>
                          <td className="py-3.5 px-4 text-xs text-[#64748B]">
                            {formatShortDate(c.resolved_at || c.created_at)}
                          </td>
                          <td className="py-3.5 px-4">
                            {pred ? (
                              <div className="space-y-1">
                                <Badge
                                  variant="outline"
                                  className={severityBadgeStyles[pred.predicted_grade]}
                                >
                                  {formatDRGrade(pred.predicted_grade)}
                                </Badge>
                                {pred.output_type === 'ordinal_regression' &&
                                  pred.regression_score !== null &&
                                  pred.regression_score !== undefined && (
                                    <p className="text-[11px] text-[#64748B]">
                                      Score: {pred.regression_score.toFixed(2)}/4.0
                                    </p>
                                  )}
                              </div>
                            ) : (
                              <span className="text-xs text-[#64748B]">Not run</span>
                            )}
                          </td>
                          <td className="py-3.5 px-4">
                            {review ? (
                              <div className="space-y-1">
                                <Badge
                                  variant="outline"
                                  className={severityBadgeStyles[review.clinician_grade]}
                                >
                                  {formatDRGrade(review.clinician_grade)}
                                </Badge>
                                <p className="text-[11px] text-[#64748B]">
                                  Reviewed
                                </p>
                              </div>
                            ) : (
                              <span className="text-xs text-[#64748B]">Pending Review</span>
                            )}
                          </td>
                          <td className="py-3.5 px-4">
                            <Badge variant="outline" className={statusBadgeStyles[c.status]}>
                              {c.status}
                            </Badge>
                          </td>
                          <td className="py-3.5 pl-4 text-right">
                            <Link href={`/cases/${c.id}`}>
                              <Button
                                variant="outline"
                                size="sm"
                                className="h-8 border-[#E2E8F0] bg-white text-xs text-[#172B4D] hover:bg-[#EFF6FF] hover:text-[#2563EB]"
                              >
                                View Details
                              </Button>
                            </Link>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* Mobile Cards (375px-safe) */}
              <div className="space-y-3 md:hidden">
                {filteredCases.map((c) => {
                  const pred = c.latest_prediction;
                  const review = c.clinician_review;

                  return (
                    <div
                      key={c.id}
                      className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-3"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="truncate font-medium text-sm text-[#172B4D]">
                            {c.patient_name}
                          </p>
                          <p className="text-xs text-[#64748B]">
                            {c.patient_identifier} ·{' '}
                            <span className="font-mono">{c.id.slice(0, 8)}</span>
                          </p>
                        </div>
                        <Badge variant="outline" className={statusBadgeStyles[c.status]}>
                          {c.status}
                        </Badge>
                      </div>

                      <div className="grid grid-cols-2 gap-2 text-xs">
                        <div>
                          <span className="block text-[#64748B]">AI-Predicted</span>
                          {pred ? (
                            <span className="font-medium text-[#172B4D]">
                              {formatDRGrade(pred.predicted_grade)}
                            </span>
                          ) : (
                            <span className="text-[#64748B]">Not run</span>
                          )}
                        </div>
                        <div>
                          <span className="block text-[#64748B]">Clinician-Confirmed</span>
                          {review ? (
                            <span className="font-medium text-emerald-700">
                              {formatDRGrade(review.clinician_grade)}
                            </span>
                          ) : (
                            <span className="text-[#64748B]">Pending Review</span>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center justify-between border-t border-[#E2E8F0] pt-2 text-xs">
                        <span className="text-[#64748B]">
                          Resolved {formatShortDate(c.resolved_at || c.created_at)}
                        </span>
                        <Link href={`/cases/${c.id}`}>
                          <Button
                            variant="outline"
                            size="sm"
                            className="h-8 border-[#E2E8F0] bg-white text-xs text-[#172B4D]"
                          >
                            View Details
                          </Button>
                        </Link>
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

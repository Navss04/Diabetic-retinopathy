'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  Activity,
  AlertCircle,
  Calendar,
  CheckCircle2,
  Clock,
  Eye,
  Plus,
  RefreshCw,
  Search,
} from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { apiClient, ApiError } from '@/lib/api-client';
import { Case, CaseStatus, DRSeverity, formatDRGrade } from '@/lib/types';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Input } from '@/components/ui/input';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Alert, AlertDescription } from '@/components/ui/alert';

const SEVERITY_ORDER: DRSeverity[] = ['None', 'Mild', 'Moderate', 'Severe', 'Proliferative'];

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

function formatShortDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

export default function DashboardPage() {
  const { user } = useAuth();
  const [cases, setCases] = useState<Case[]>([]);
  const [totalCount, setTotalCount] = useState<number>(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [searchTerm, setSearchTerm] = useState('');
  const [activeTab, setActiveTab] = useState('all');

  const loadCases = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    setError('');
    try {
      const res = await apiClient.listCases({ page: 1, page_size: 100 });
      setCases(res.items);
      setTotalCount(res.total);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load screening cases');
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    loadCases();
  }, [loadCases]);

  const stats = useMemo(() => {
    const sevenDaysAgo = Date.now() - 7 * 24 * 60 * 60 * 1000;
    return {
      total: totalCount || cases.length,
      pendingReviews: cases.filter((c) => !c.clinician_review).length,
      resolved: cases.filter((c) => c.status === 'Resolved').length,
      recentScreenings: cases.filter((c) => new Date(c.created_at).getTime() >= sevenDaysAgo).length,
      pendingStatus: cases.filter((c) => c.status === 'Pending').length,
      inProgressStatus: cases.filter((c) => c.status === 'In Progress').length,
    };
  }, [cases, totalCount]);

  const activitySeries = useMemo(() => {
    const countsByDay = new Map<string, { label: string; screenings: number; ts: number }>();
    for (const c of cases) {
      const d = new Date(c.created_at);
      if (Number.isNaN(d.getTime())) continue;
      const key = d.toISOString().slice(0, 10);
      const existing = countsByDay.get(key);
      if (existing) {
        existing.screenings += 1;
      } else {
        countsByDay.set(key, {
          label: d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
          screenings: 1,
          ts: new Date(key).getTime(),
        });
      }
    }
    return Array.from(countsByDay.values())
      .sort((a, b) => a.ts - b.ts)
      .slice(-14);
  }, [cases]);

  const severityDistribution = useMemo(() => {
    return SEVERITY_ORDER.map((grade) => ({
      grade: formatDRGrade(grade),
      aiPredicted: cases.filter((c) => c.latest_prediction?.predicted_grade === grade).length,
      clinicianConfirmed: cases.filter((c) => c.clinician_review?.clinician_grade === grade).length,
    }));
  }, [cases]);

  const hasAnySeverityData = useMemo(
    () => severityDistribution.some((row) => row.aiPredicted > 0 || row.clinicianConfirmed > 0),
    [severityDistribution]
  );

  const filteredCases = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();
    return cases.filter((c) => {
      const matchesSearch =
        !query ||
        c.patient_name.toLowerCase().includes(query) ||
        c.patient_identifier.toLowerCase().includes(query) ||
        c.id.toLowerCase().includes(query);

      if (activeTab === 'all') return matchesSearch;
      return matchesSearch && c.status === activeTab;
    });
  }, [cases, searchTerm, activeTab]);

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      {/* Toolbar */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-[#172B4D]">
            Screening Overview
          </h2>
          <p className="text-sm text-[#64748B]">
            Real-time case metrics, severity breakdown, and recent screening activity
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={loadCases}
            disabled={loading}
            className="gap-2 border-[#E2E8F0] bg-white text-[#172B4D] hover:bg-[#F8FAFC]"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </Button>
          {user?.role !== 'researcher' && (
            <Link href="/screening">
              <Button
                size="sm"
                className="gap-2 bg-[#2563EB] text-white hover:bg-[#1D4ED8]"
              >
                <Plus className="h-4 w-4" />
                New Screening
              </Button>
            </Link>
          )}
        </div>
      </div>

      {error && (
        <Alert variant="destructive" className="border-red-200 bg-red-50 text-red-800">
          <AlertCircle className="h-4 w-4" />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {/* 4 Statistics Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          title="Total Cases"
          value={stats.total}
          subtitle="Recorded in database"
          icon={<Activity className="h-4 w-4 text-[#2563EB]" />}
          loading={loading}
        />
        <MetricCard
          title="Pending Reviews"
          value={stats.pendingReviews}
          subtitle="Awaiting clinician assessment"
          icon={<Clock className="h-4 w-4 text-amber-600" />}
          loading={loading}
        />
        <MetricCard
          title="Resolved Cases"
          value={stats.resolved}
          subtitle="Completed workflow"
          icon={<CheckCircle2 className="h-4 w-4 text-emerald-600" />}
          loading={loading}
        />
        <MetricCard
          title="Recent Screenings"
          value={stats.recentScreenings}
          subtitle="Last 7 days"
          icon={<Calendar className="h-4 w-4 text-[#2563EB]" />}
          loading={loading}
        />
      </div>

      {/* Balanced Two-Column Analytics */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Left: Screening Activity */}
        <Card className="border-[#E2E8F0] bg-white shadow-none">
          <CardHeader className="pb-3">
            <CardTitle className="text-base font-semibold text-[#172B4D]">
              Screening Activity
            </CardTitle>
            <CardDescription className="text-xs text-[#64748B]">
              Daily uploaded cases recorded in the database
            </CardDescription>
          </CardHeader>
          <CardContent>
            {loading ? (
              <div className="h-56 w-full animate-pulse rounded-md bg-[#F8FAFC]" />
            ) : activitySeries.length === 0 ? (
              <div className="flex h-56 flex-col items-center justify-center rounded-md border border-dashed border-[#E2E8F0] bg-[#F8FAFC] px-4 text-center">
                <Calendar className="mb-2 h-6 w-6 text-[#64748B]" />
                <p className="text-sm font-medium text-[#172B4D]">No screening activity yet</p>
                <p className="mt-1 text-xs text-[#64748B]">
                  Upload a retinal fundus image to begin recording screening volume.
                </p>
              </div>
            ) : (
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={activitySeries} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                    <XAxis
                      dataKey="label"
                      tick={{ fill: '#64748B', fontSize: 11 }}
                      axisLine={{ stroke: '#E2E8F0' }}
                      tickLine={false}
                    />
                    <YAxis
                      allowDecimals={false}
                      tick={{ fill: '#64748B', fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#FFFFFF',
                        borderColor: '#E2E8F0',
                        borderRadius: '6px',
                        fontSize: '12px',
                        color: '#172B4D',
                      }}
                    />
                    <Bar
                      dataKey="screenings"
                      name="Cases"
                      fill="#2563EB"
                      radius={[4, 4, 0, 0]}
                      maxBarSize={36}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Right: DR Severity Distribution */}
        <Card className="border-[#E2E8F0] bg-white shadow-none">
          <CardHeader className="pb-3">
            <CardTitle className="text-base font-semibold text-[#172B4D]">
              DR Severity Distribution
            </CardTitle>
            <CardDescription className="text-xs text-[#64748B]">
              AI-predicted grades and clinician-confirmed grades tracked separately
            </CardDescription>
          </CardHeader>
          <CardContent>
            {loading ? (
              <div className="h-56 w-full animate-pulse rounded-md bg-[#F8FAFC]" />
            ) : !hasAnySeverityData ? (
              <div className="flex h-56 flex-col items-center justify-center rounded-md border border-dashed border-[#E2E8F0] bg-[#F8FAFC] px-4 text-center">
                <Activity className="mb-2 h-6 w-6 text-[#64748B]" />
                <p className="text-sm font-medium text-[#172B4D]">No severity grades recorded</p>
                <p className="mt-1 text-xs text-[#64748B]">
                  Run model inference or submit a clinician review to populate grade counts.
                </p>
              </div>
            ) : (
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={severityDistribution}
                    margin={{ top: 8, right: 8, left: -20, bottom: 0 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                    <XAxis
                      dataKey="grade"
                      tick={{ fill: '#64748B', fontSize: 11 }}
                      axisLine={{ stroke: '#E2E8F0' }}
                      tickLine={false}
                    />
                    <YAxis
                      allowDecimals={false}
                      tick={{ fill: '#64748B', fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#FFFFFF',
                        borderColor: '#E2E8F0',
                        borderRadius: '6px',
                        fontSize: '12px',
                        color: '#172B4D',
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: '12px', color: '#64748B' }} />
                    <Bar
                      dataKey="aiPredicted"
                      name="AI-Predicted"
                      fill="#2563EB"
                      radius={[4, 4, 0, 0]}
                      maxBarSize={24}
                    />
                    <Bar
                      dataKey="clinicianConfirmed"
                      name="Clinician-Confirmed"
                      fill="#0D9488"
                      radius={[4, 4, 0, 0]}
                      maxBarSize={24}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Recent Cases Table */}
      <Card id="cases" className="border-[#E2E8F0] bg-white shadow-none">
        <CardHeader className="pb-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle className="text-base font-semibold text-[#172B4D]">
                Recent Cases
              </CardTitle>
              <CardDescription className="text-xs text-[#64748B]">
                Screening records, model outputs, and clinician review status
              </CardDescription>
            </div>
            <div className="relative w-full sm:w-72">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]" />
              <Input
                placeholder="Search by patient, study ID, or case ID..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="border-[#E2E8F0] bg-[#F8FAFC] pl-9 text-sm text-[#172B4D] placeholder:text-[#64748B]"
              />
            </div>
          </div>
        </CardHeader>

        <CardContent>
          <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
            <TabsList className="mb-4 grid w-full grid-cols-2 gap-1 bg-[#F8FAFC] p-1 sm:grid-cols-4 border border-[#E2E8F0]">
              <TabsTrigger value="all" className="text-xs sm:text-sm">
                All ({cases.length})
              </TabsTrigger>
              <TabsTrigger value="Pending" className="text-xs sm:text-sm">
                Pending ({stats.pendingStatus})
              </TabsTrigger>
              <TabsTrigger value="In Progress" className="text-xs sm:text-sm">
                In Progress ({stats.inProgressStatus})
              </TabsTrigger>
              <TabsTrigger value="Resolved" className="text-xs sm:text-sm">
                Resolved ({stats.resolved})
              </TabsTrigger>
            </TabsList>

            <TabsContent value={activeTab} className="mt-0">
              {loading ? (
                <div className="space-y-3 py-2">
                  {[1, 2, 3].map((row) => (
                    <div
                      key={row}
                      className="h-14 w-full animate-pulse rounded-md bg-[#F8FAFC] border border-[#E2E8F0]"
                    />
                  ))}
                </div>
              ) : filteredCases.length === 0 ? (
                <div className="flex flex-col items-center justify-center rounded-md border border-dashed border-[#E2E8F0] bg-[#F8FAFC] py-12 px-4 text-center">
                  <Eye className="mb-2 h-7 w-7 text-[#64748B]" />
                  <p className="text-sm font-medium text-[#172B4D]">No cases found</p>
                  <p className="mt-1 text-xs text-[#64748B]">
                    {searchTerm
                      ? 'No cases match the current search filter.'
                      : 'Create a new screening to populate case records.'}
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
                          <th className="py-3 px-4">Predicted DR Grade</th>
                          <th className="py-3 px-4">Clinician Review</th>
                          <th className="py-3 px-4">Case Status</th>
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
                              <td className="py-3.5 px-4">
                                {pred ? (
                                  <Badge
                                    variant="outline"
                                    className={severityBadgeStyles[pred.predicted_grade]}
                                  >
                                    {formatDRGrade(pred.predicted_grade)}
                                  </Badge>
                                ) : (
                                  <span className="text-xs text-[#64748B]">Not run</span>
                                )}
                              </td>
                              <td className="py-3.5 px-4">
                                {review ? (
                                  <span className="text-xs font-medium text-emerald-700">
                                    Reviewed ({formatDRGrade(review.clinician_grade)})
                                  </span>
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

                  {/* Mobile Card List (375px-safe, zero horizontal overflow) */}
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
                                {c.patient_identifier} · <span className="font-mono">{c.id.slice(0, 8)}</span>
                              </p>
                            </div>
                            <Badge variant="outline" className={statusBadgeStyles[c.status]}>
                              {c.status}
                            </Badge>
                          </div>

                          <div className="grid grid-cols-2 gap-2 text-xs">
                            <div>
                              <span className="block text-[#64748B]">Screening Date</span>
                              <span className="font-medium text-[#172B4D]">
                                {formatShortDate(c.created_at)}
                              </span>
                            </div>
                            <div>
                              <span className="block text-[#64748B]">Predicted Grade</span>
                              {pred ? (
                                <span className="font-medium text-[#172B4D]">
                                  {formatDRGrade(pred.predicted_grade)}
                                </span>
                              ) : (
                                <span className="text-[#64748B]">Not run</span>
                              )}
                            </div>
                          </div>

                          <div className="flex items-center justify-between pt-1 border-t border-[#E2E8F0]">
                            <span className="text-xs text-[#64748B]">
                              {review
                                ? `Reviewed: ${formatDRGrade(review.clinician_grade)}`
                                : 'Pending Review'}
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
            </TabsContent>
          </Tabs>
        </CardContent>
      </Card>

      {/* Subtle Research Disclaimer */}
      <footer className="border-t border-[#E2E8F0] pt-4 pb-2 text-center">
        <p className="text-xs text-[#64748B]">
          Research Use Only. Model outputs are not clinical diagnoses and require appropriate human interpretation.
        </p>
      </footer>
    </div>
  );
}

function MetricCard({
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

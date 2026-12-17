'use client';

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { DRSeverity, Prediction } from '@/lib/types';
import { Badge } from '@/components/ui/badge';

const GRADE_DISPLAY: { key: DRSeverity; label: string; range: string }[] = [
  { key: 'None', label: 'No DR', range: '< 0.5' },
  { key: 'Mild', label: 'Mild', range: '0.5 – 1.5' },
  { key: 'Moderate', label: 'Moderate', range: '1.5 – 2.5' },
  { key: 'Severe', label: 'Severe', range: '2.5 – 3.5' },
  { key: 'Proliferative', label: 'Proliferative DR', range: '>= 3.5' },
];

interface PredictionChartProps {
  prediction: Prediction;
}

export function PredictionChart({ prediction }: PredictionChartProps) {
  const isOrdinal =
    prediction.output_type === 'ordinal_regression' ||
    (prediction.regression_score !== null && prediction.regression_score !== undefined);

  if (isOrdinal) {
    const rawScore = prediction.regression_score ?? 0;
    const clampedPct = Math.max(0, Math.min(100, (rawScore / 4.0) * 100));

    return (
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="space-y-0.5">
            <p className="text-sm font-medium text-foreground">
              Ordinal Regression Severity Scale (0.0 – 4.0)
            </p>
            <p className="text-xs text-muted-foreground">
              Model: {prediction.model_name} ({prediction.model_version}) · Latency:{' '}
              {prediction.inference_time_ms} ms
              {prediction.weights_sha256 ? ` · SHA-256: ${prediction.weights_sha256.slice(0, 12)}...` : ''}
            </p>
          </div>
          <Badge variant="outline" className="text-xs whitespace-normal h-auto py-1 text-left sm:text-center">
            Research Use Only · Ordinal Regression (No 5-Class Probabilities)
          </Badge>
        </div>

        <div className="rounded-lg border border-border/30 bg-accent/5 p-4 space-y-3">
          <div className="flex items-baseline justify-between">
            <span className="text-sm text-muted-foreground">Continuous Regression Output</span>
            <span className="text-2xl font-bold text-primary">
              {rawScore.toFixed(4)} <span className="text-sm font-normal text-muted-foreground">/ 4.00</span>
            </span>
          </div>

          <div className="relative w-full h-4 rounded-full bg-border/30 overflow-hidden">
            <div
              className="h-full bg-[#2563EB] transition-all"
              style={{ width: `${clampedPct}%` }}
            />
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 pt-1 text-center">
            {GRADE_DISPLAY.map(({ key, label, range }) => {
              const active = key === prediction.predicted_grade;
              return (
                <div
                  key={key}
                  className={`rounded-md p-2 border text-xs ${
                    active
                      ? 'border-primary bg-primary/10 font-semibold text-foreground'
                      : 'border-border/20 text-muted-foreground'
                  }`}
                >
                  <div>{label}</div>
                  <div className="text-[11px] opacity-80">{range}</div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    );
  }

  const data = GRADE_DISPLAY.map(({ key, label }) => {
    const raw = prediction.probabilities_json?.[key] ?? 0;
    return {
      key,
      label,
      percentage: Number((raw * 100).toFixed(2)),
      isPredicted: key === prediction.predicted_grade,
    };
  });

  const isCalibrated = Boolean(prediction.is_calibrated);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="space-y-0.5">
          <p className="text-sm font-medium text-foreground">Five-Class Probability Distribution</p>
          <p className="text-xs text-muted-foreground">
            Model: {prediction.model_name} ({prediction.model_version}) · Latency:{' '}
            {prediction.inference_time_ms} ms
          </p>
        </div>
        <Badge variant="outline" className="text-xs">
          {isCalibrated ? 'Calibrated Probabilities' : 'Uncalibrated Softmax Scores'}
        </Badge>
      </div>

      <div className="w-full h-64" aria-label="Five-class diabetic retinopathy probability bar chart">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 10, right: 16, left: 0, bottom: 8 }}>
            <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
            <XAxis dataKey="label" tick={{ fontSize: 12 }} />
            <YAxis
              domain={[0, 100]}
              unit="%"
              tick={{ fontSize: 12 }}
              width={48}
            />
            <Tooltip
              formatter={(value: number) => [`${value.toFixed(2)}%`, 'Probability']}
            />
            <Bar dataKey="percentage" radius={[4, 4, 0, 0]}>
              {data.map((entry) => (
                <Cell
                  key={entry.key}
                  fill={entry.isPredicted ? 'hsl(var(--primary))' : 'hsl(var(--muted-foreground) / 0.35)'}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

import { ApiError, apiRequest, getAccessToken, API_BASE } from './client';

export interface Rates {
  delivered: number;
  late: number;
  on_time_rate: number | null;
}

export interface AnalyticsSummary {
  period: { start: string; end: string };
  totals: Rates & {
    on_time: number;
    avg_delay_minutes: number | null;
    failed_attempts: number;
  };
  daily: (Rates & { date: string })[];
  by_zone: (Rates & {
    zone: { id: number; name: string };
    avg_delay_minutes: number | null;
    failed_attempts: number;
  })[];
  heatmap: {
    zone_id: number;
    hour: number;
    delivered: number;
    late: number;
    late_rate: number | null;
    small_sample: boolean;
  }[];
  delay_reasons: { reason: string; label: string; count: number; share: number | null }[];
  assignments: {
    decisions: number;
    overrides: number;
    override_rate: number | null;
    on_time_rate_when_overridden: number | null;
    on_time_rate_when_accepted: number | null;
  };
}

export interface Period {
  from: string;
  to: string;
}

const query = (period: Period) => `?from=${period.from}&to=${period.to}`;

export const getAnalytics = (period: Period, signal?: AbortSignal) =>
  apiRequest<AnalyticsSummary>(`/analytics/summary/${query(period)}`, { signal });

/** Download the period's shipments as CSV through the browser's save dialog. */
export async function downloadShipmentsCsv(period: Period): Promise<void> {
  const token = getAccessToken();
  const response = await fetch(`${API_BASE}/analytics/export/${query(period)}`, {
    headers: { Accept: 'text/csv', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    credentials: 'same-origin',
  });
  if (!response.ok) {
    throw new ApiError(
      response.status,
      response.status === 429
        ? 'Too many exports. Please wait a minute and try again.'
        : 'Could not export shipments.',
    );
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `routewise-shipments-${period.from}-to-${period.to}.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

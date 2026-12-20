import type { AnalyticsSummary } from '../api/analytics';

export const ANALYTICS: AnalyticsSummary = {
  period: { start: '2026-12-14', end: '2026-12-20' },
  totals: {
    delivered: 120,
    on_time: 90,
    late: 30,
    on_time_rate: 0.75,
    avg_delay_minutes: 47.5,
    failed_attempts: 12,
  },
  daily: [
    { date: '2026-12-19', delivered: 60, late: 15, on_time_rate: 0.75 },
    { date: '2026-12-20', delivered: 0, late: 0, on_time_rate: null },
  ],
  by_zone: [
    {
      zone: { id: 1, name: 'Gulshan' },
      delivered: 80,
      late: 24,
      on_time_rate: 0.7,
      avg_delay_minutes: 50,
      failed_attempts: 8,
    },
    {
      zone: { id: 2, name: 'Uttara' },
      delivered: 0,
      late: 0,
      on_time_rate: null,
      avg_delay_minutes: null,
      failed_attempts: 0,
    },
  ],
  heatmap: [
    { zone_id: 1, hour: 9, delivered: 20, late: 10, late_rate: 0.5, small_sample: false },
    { zone_id: 1, hour: 11, delivered: 3, late: 0, late_rate: 0, small_sample: true },
  ],
  delay_reasons: [
    { reason: 'traffic', label: 'Traffic congestion', count: 9, share: 0.75 },
    { reason: 'weather', label: 'Weather or waterlogging', count: 3, share: 0.25 },
  ],
  assignments: {
    decisions: 100,
    overrides: 20,
    override_rate: 0.2,
    on_time_rate_when_overridden: 0.6,
    on_time_rate_when_accepted: 0.8,
  },
};

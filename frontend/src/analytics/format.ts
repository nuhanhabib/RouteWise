import type { Period } from '../api/analytics';

export function percent(rate: number | null, digits = 0): string {
  return rate === null ? 'No data' : `${(rate * 100).toFixed(digits)}%`;
}

export function minutes(value: number | null): string {
  if (value === null) return 'No late deliveries';
  const rounded = Math.round(value);
  if (rounded < 60) return `${rounded} min`;
  const hours = Math.floor(rounded / 60);
  const rest = rounded % 60;
  return rest ? `${hours} h ${rest} min` : `${hours} h`;
}

/** Sequential blue ramp for late rates: light means few late, dark means many. */
const HEAT_STEPS = [
  { upTo: 0.1, background: '#cce3fd', text: '#0e3d7e' },
  { upTo: 0.2, background: '#84b9f3', text: '#0e3d7e' },
  { upTo: 0.35, background: '#338ced', text: '#ffffff' },
  { upTo: 0.5, background: '#1b64be', text: '#ffffff' },
  { upTo: Infinity, background: '#0e3d7e', text: '#ffffff' },
];

const HEAT_FALLBACK = { background: '#0e3d7e', text: '#ffffff' };

export function heatColor(rate: number): { background: string; text: string } {
  const step = HEAT_STEPS.find((candidate) => rate < candidate.upTo) ?? HEAT_STEPS[4];
  return step ? { background: step.background, text: step.text } : HEAT_FALLBACK;
}

export const HEAT_LEGEND = [
  { label: 'Under 10%', ...heatColor(0) },
  { label: '10-20%', ...heatColor(0.15) },
  { label: '20-35%', ...heatColor(0.3) },
  { label: '35-50%', ...heatColor(0.4) },
  { label: '50% or more', ...heatColor(0.6) },
];

export const SERIES_COLOR = '#2370cd';

/** The last `days` days, ending today, as Dhaka calendar dates. */
export function periodFor(days: number, today: Date = new Date()): Period {
  const format = (date: Date) =>
    new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Dhaka' }).format(date);
  const start = new Date(today.getTime() - (days - 1) * 24 * 60 * 60 * 1000);
  return { from: format(start), to: format(today) };
}

import type { OverrideReason } from './api/delivery';
import type { AuditEntry } from './api/members';
import { OVERRIDE_REASON_LABELS } from './delivery/labels';

/** Render an audit entry's change set as one line of plain text. */
export function describeChanges(changes: AuditEntry['changes']): string {
  if (isOverride(changes)) {
    const { recommended, chosen, reason, note } = changes;
    const rank = chosen.rank ? ` (ranked ${chosen.rank})` : '';
    const text = `Recommended ${recommended.rider}, chose ${chosen.rider}${rank}; reason: ${
      OVERRIDE_REASON_LABELS[reason as OverrideReason] ?? reason
    }`;
    return note ? `${text}; note: ${note}` : text;
  }
  return Object.entries(changes)
    .map(([field, value]) => {
      if (value && typeof value === 'object' && 'from' in value && 'to' in value) {
        const { from, to } = value as { from: unknown; to: unknown };
        return `${field}: ${String(from)} to ${String(to)}`;
      }
      if (value && typeof value === 'object') {
        return `${field}: ${Object.values(value).map(String).join(', ')}`;
      }
      return `${field}: ${String(value)}`;
    })
    .join('; ');
}

interface OverrideChanges {
  recommended: { rider: string };
  chosen: { rider: string; rank: number | null };
  reason: string;
  note: string;
}

function isOverride(
  changes: Record<string, unknown>,
): changes is Record<string, unknown> & OverrideChanges {
  const { recommended, chosen } = changes as Partial<OverrideChanges>;
  return typeof recommended?.rider === 'string' && typeof chosen?.rider === 'string';
}

const dateTimeFormat = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'Asia/Dhaka',
});

/** Dates are shown in Dhaka time regardless of the viewer's own time zone. */
export function formatDateTime(iso: string | null): string {
  return iso ? dateTimeFormat.format(new Date(iso)) : '';
}

/** Value for an <input type="datetime-local">, in the browser's local time. */
export function toDateTimeLocal(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
}

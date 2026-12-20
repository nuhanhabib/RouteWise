import type { AuditEntry } from './api/members';

/** Render a change set such as {"role": {"from": "viewer", "to": "admin"}} as plain text. */
export function describeChanges(changes: AuditEntry['changes']): string {
  return Object.entries(changes)
    .map(([field, value]) => {
      if (value && typeof value === 'object' && 'from' in value && 'to' in value) {
        const { from, to } = value as { from: unknown; to: unknown };
        return `${field}: ${String(from)} to ${String(to)}`;
      }
      return `${field}: ${String(value)}`;
    })
    .join('; ');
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

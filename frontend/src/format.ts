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

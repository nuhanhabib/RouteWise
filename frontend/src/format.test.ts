import { describe, expect, it } from 'vitest';

import { describeChanges } from './format';

describe('describeChanges', () => {
  it('formats before and after values', () => {
    expect(describeChanges({ role: { from: 'viewer', to: 'admin' } })).toBe(
      'role: viewer to admin',
    );
  });

  it('formats plain values and joins multiple fields', () => {
    expect(describeChanges({ role: 'dispatcher', note: 'x' })).toBe('role: dispatcher; note: x');
  });

  it('returns an empty string when nothing changed', () => {
    expect(describeChanges({})).toBe('');
  });
});

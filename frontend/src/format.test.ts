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

describe('describeChanges for overrides', () => {
  it('summarises who was recommended, who was chosen and why', () => {
    expect(
      describeChanges({
        recommended: { rider: 'Shafiq Islam', score: 81 },
        chosen: { rider: 'Rubel Hossain', rank: 2, score: 64 },
        reason: 'knows_area',
        note: 'Regular customer',
      }),
    ).toBe(
      'Recommended Shafiq Islam, chose Rubel Hossain (ranked 2); reason: Rider knows the area or customer; note: Regular customer',
    );
  });
});

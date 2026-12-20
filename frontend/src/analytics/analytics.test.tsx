import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { ANALYTICS } from '../test/analyticsFixtures';
import { heatColor, minutes, percent, periodFor } from './format';
import { LateRateHeatmap } from './LateRateHeatmap';

describe('format helpers', () => {
  it('formats rates and says when there is no data', () => {
    expect(percent(0.756, 1)).toBe('75.6%');
    expect(percent(null)).toBe('No data');
  });

  it('formats minutes as readable durations', () => {
    expect(minutes(47.4)).toBe('47 min');
    expect(minutes(125)).toBe('2 h 5 min');
    expect(minutes(120)).toBe('2 h');
    expect(minutes(null)).toBe('No late deliveries');
  });

  it('maps higher late rates to darker steps of one hue', () => {
    const steps = [0, 0.15, 0.3, 0.45, 0.9].map((rate) => heatColor(rate).background);
    expect(new Set(steps).size).toBe(5);
    expect(heatColor(0).text).not.toBe(heatColor(0.9).text);
  });

  it('builds an inclusive period in Dhaka calendar days', () => {
    // 20:00 UTC on 19 Dec is already 02:00 on 20 Dec in Dhaka.
    expect(periodFor(7, new Date('2026-12-19T20:00:00Z'))).toEqual({
      from: '2026-12-14',
      to: '2026-12-20',
    });
  });
});

describe('LateRateHeatmap', () => {
  it('renders a labelled table with one cell per zone and hour', () => {
    render(
      <LateRateHeatmap cells={ANALYTICS.heatmap} zones={ANALYTICS.by_zone.map((z) => z.zone)} />,
    );
    const table = screen.getByRole('table', { name: 'Late rate by zone and hour of delivery' });

    expect(within(table).getByRole('rowheader', { name: 'Gulshan' })).toBeVisible();
    expect(within(table).queryByRole('rowheader', { name: 'Uttara' })).toBeNull();
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((h) => h.textContent),
    ).toEqual(['Zone', '09', '10', '11']);
    expect(within(table).getByLabelText('Gulshan, 09:00: 10 of 20 late (50%)')).toHaveTextContent(
      '50',
    );
    expect(
      within(table).getByLabelText('Gulshan, 11:00: 0 of 3 late (0%), small sample'),
    ).toBeVisible();
  });

  it('says so when there are no deliveries', () => {
    render(<LateRateHeatmap cells={[]} zones={[]} />);
    expect(screen.getByText('No deliveries in this period.')).toBeVisible();
  });
});

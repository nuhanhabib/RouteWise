import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { SHIPMENT } from '../test/deliveryFixtures';
import { RiskBadge } from './RiskBadge';
import { RiskBreakdown } from './RiskBreakdown';

if (!SHIPMENT.risk) throw new Error('Fixture shipment must carry a risk assessment.');
const RISK = SHIPMENT.risk;

describe('RiskBreakdown', () => {
  it('shows the score, level and every factor with its explanation', () => {
    render(<RiskBreakdown risk={RISK} />);
    const card = screen.getByRole('region', { name: 'Delay risk' });

    expect(within(card).getByText('58')).toBeVisible();
    expect(within(card).getByText('Medium risk')).toBeVisible();
    for (const factor of RISK.factors) {
      expect(within(card).getByText(factor.explanation)).toBeVisible();
    }
  });

  it('lists the biggest contributors first', () => {
    render(<RiskBreakdown risk={RISK} />);
    const labels = within(screen.getByRole('list'))
      .getAllByRole('listitem')
      .map((item) => item.querySelector('p')?.textContent);
    expect(labels).toEqual([
      'Zone congestion',
      'Promised window',
      'Rider history',
      'Distance',
      'Rider load',
    ]);
  });

  it('labels each bar with its points for screen readers', () => {
    render(<RiskBreakdown risk={RISK} />);
    expect(
      screen.getByRole('progressbar', { name: 'Zone congestion: 22.5 of 25 points' }),
    ).toBeVisible();
  });
});

describe('RiskBadge', () => {
  it('reads out level and score', () => {
    render(<RiskBadge risk={{ score: 72, level: 'high' }} />);
    expect(screen.getByLabelText('Delay risk high, 72 out of 100')).toHaveTextContent('High 72');
  });
});

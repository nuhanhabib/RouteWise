import Chip from '@mui/material/Chip';

import type { RiskSummary } from '../api/delivery';
import { RISK_COLORS, RISK_LABELS } from './labels';

export function RiskBadge({ risk }: { risk: RiskSummary }) {
  return (
    <Chip
      size="small"
      variant="outlined"
      color={RISK_COLORS[risk.level]}
      label={`${RISK_LABELS[risk.level]} ${risk.score}`}
      aria-label={`Delay risk ${RISK_LABELS[risk.level].toLowerCase()}, ${risk.score} out of 100`}
      sx={{ fontWeight: 600, fontVariantNumeric: 'tabular-nums' }}
    />
  );
}

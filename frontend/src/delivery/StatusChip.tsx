import Chip from '@mui/material/Chip';

import type { ShipmentStatus } from '../api/delivery';
import { STATUS_COLORS, STATUS_LABELS } from './labels';

export function StatusChip({ status }: { status: ShipmentStatus }) {
  return (
    <Chip
      size="small"
      label={STATUS_LABELS[status]}
      color={STATUS_COLORS[status]}
      variant={status === 'cancelled' ? 'outlined' : 'filled'}
    />
  );
}

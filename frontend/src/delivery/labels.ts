import type { ChipProps } from '@mui/material/Chip';

import type {
  FailureReason,
  OverrideReason,
  RiskLevel,
  ShipmentStatus,
  VehicleType,
} from '../api/delivery';

export const STATUS_LABELS: Record<ShipmentStatus, string> = {
  pending: 'Pending',
  assigned: 'Assigned',
  out_for_delivery: 'Out for delivery',
  delivered: 'Delivered',
  failed: 'Failed',
  cancelled: 'Cancelled',
};

export const STATUS_COLORS: Record<ShipmentStatus, ChipProps['color']> = {
  pending: 'default',
  assigned: 'info',
  out_for_delivery: 'primary',
  delivered: 'success',
  failed: 'error',
  cancelled: 'default',
};

export const VEHICLE_LABELS: Record<VehicleType, string> = {
  bicycle: 'Bicycle',
  motorbike: 'Motorbike',
  van: 'Van',
};

export const FAILURE_REASON_LABELS: Record<FailureReason, string> = {
  recipient_unavailable: 'Recipient unavailable',
  wrong_address: 'Wrong or incomplete address',
  traffic: 'Traffic congestion',
  vehicle_issue: 'Vehicle breakdown',
  weather: 'Weather or waterlogging',
  refused: 'Recipient refused',
  other: 'Other',
};

/** Which actions the shipment's current status allows. Mirrors the server's rules. */
export function allowedActions(status: ShipmentStatus) {
  return {
    assign: status === 'pending' || status === 'assigned' || status === 'failed',
    start: status === 'assigned',
    recordAttempt: status === 'out_for_delivery',
    cancel: status === 'pending' || status === 'assigned' || status === 'failed',
  };
}

export const RISK_LABELS: Record<RiskLevel, string> = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
};

export const RISK_COLORS = { low: 'success', medium: 'warning', high: 'error' } as const;

export const OVERRIDE_REASON_LABELS: Record<OverrideReason, string> = {
  knows_area: 'Rider knows the area or customer',
  rider_nearby: 'Rider is already nearby',
  customer_request: 'Customer or merchant request',
  balance_workload: 'Balancing workload',
  vehicle_fit: 'Vehicle suits the parcel',
  other: 'Other',
};

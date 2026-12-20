import { apiRequest } from './client';
import type { Page } from './members';

export type ShipmentStatus =
  'pending' | 'assigned' | 'out_for_delivery' | 'delivered' | 'failed' | 'cancelled';
export type VehicleType = 'bicycle' | 'motorbike' | 'van';
export type FailureReason =
  | 'recipient_unavailable'
  | 'wrong_address'
  | 'traffic'
  | 'vehicle_issue'
  | 'weather'
  | 'refused'
  | 'other';

export interface Zone {
  id: number;
  name: string;
  slug: string;
  latitude: string;
  longitude: string;
}

export interface ZoneRef {
  id: number;
  name: string;
}

export interface RiderRef {
  id: number;
  full_name: string;
}

export interface Rider {
  id: number;
  full_name: string;
  phone: string;
  vehicle_type: VehicleType;
  home_zone: ZoneRef;
  max_active_shipments: number;
  active_load: number;
  is_active: boolean;
  created_at: string;
}

export interface RiderInput {
  full_name: string;
  phone: string;
  vehicle_type: VehicleType;
  home_zone: number;
  max_active_shipments: number;
  is_active?: boolean;
}

export type RiskLevel = 'low' | 'medium' | 'high';

export interface RiskSummary {
  score: number;
  level: RiskLevel;
}

export interface RiskFactor {
  key: 'window' | 'congestion' | 'distance' | 'history' | 'load';
  label: string;
  weight: number;
  intensity: number;
  points: number;
  explanation: string;
}

export interface RiskDetail extends RiskSummary {
  factors: RiskFactor[];
}

export interface Shipment {
  id: number;
  tracking_code: string;
  recipient_name: string;
  pickup_zone: ZoneRef;
  dropoff_zone: ZoneRef;
  distance_km: string;
  promised_by: string;
  status: ShipmentStatus;
  status_label: string;
  rider: RiderRef | null;
  delivered_at: string | null;
  is_late: boolean;
  /** Null once a shipment is delivered or cancelled. */
  risk: RiskSummary | null;
  created_at: string;
}

export interface Attempt {
  id: number;
  rider: RiderRef;
  attempted_at: string;
  outcome: 'delivered' | 'failed';
  outcome_label: string;
  failure_reason: FailureReason | '';
  failure_reason_label: string;
  notes: string;
}

export interface ShipmentDetail extends Omit<Shipment, 'risk'> {
  risk: RiskDetail | null;
  recipient_phone: string;
  delivery_address: string;
  weight_kg: string;
  assigned_at: string | null;
  created_by_email: string | null;
  attempts: Attempt[];
}

export interface ShipmentInput {
  recipient_name: string;
  recipient_phone: string;
  delivery_address: string;
  pickup_zone: number;
  dropoff_zone: number;
  promised_by: string;
  distance_km?: string;
  weight_kg?: string;
}

export interface AttemptInput {
  outcome: 'delivered' | 'failed';
  failure_reason?: FailureReason;
  notes?: string;
}

export interface ShipmentFilters {
  page: number;
  status?: ShipmentStatus | '';
  dropoffZone?: number | '';
  search?: string;
}

export interface RiderFilters {
  page?: number;
  pageSize?: number;
  active?: boolean;
  search?: string;
}

function query(params: Record<string, string | number | boolean | undefined | ''>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : '';
}

export const listZones = (signal?: AbortSignal) => apiRequest<Zone[]>('/zones/', { signal });

export const listRiders = (filters: RiderFilters, signal?: AbortSignal) =>
  apiRequest<Page<Rider>>(
    `/riders/${query({
      page: filters.page ?? 1,
      page_size: filters.pageSize,
      active: filters.active,
      search: filters.search,
    })}`,
    { signal },
  );

export const createRider = (input: RiderInput) =>
  apiRequest<Rider>('/riders/', { method: 'POST', body: input });

export const updateRider = (id: number, input: Partial<RiderInput>) =>
  apiRequest<Rider>(`/riders/${id}/`, { method: 'PATCH', body: input });

export const listShipments = (filters: ShipmentFilters, signal?: AbortSignal) =>
  apiRequest<Page<Shipment>>(
    `/shipments/${query({
      page: filters.page,
      status: filters.status,
      dropoff_zone: filters.dropoffZone,
      search: filters.search,
    })}`,
    { signal },
  );

export const getShipment = (id: number, signal?: AbortSignal) =>
  apiRequest<ShipmentDetail>(`/shipments/${id}/`, { signal });

export const createShipment = (input: ShipmentInput) =>
  apiRequest<ShipmentDetail>('/shipments/', { method: 'POST', body: input });

export type OverrideReason =
  'knows_area' | 'rider_nearby' | 'customer_request' | 'balance_workload' | 'vehicle_fit' | 'other';

export interface RankComponent {
  key: 'risk' | 'proximity' | 'capacity';
  label: string;
  weight: number;
  points: number;
  explanation: string;
}

export interface RankedRider {
  rank: number;
  recommended: boolean;
  rider: RiderRef;
  home_zone: string;
  score: number;
  projected_risk: RiskSummary;
  components: RankComponent[];
}

export interface Recommendations {
  unavailable: number;
  riders: RankedRider[];
}

export interface AssignInput {
  rider: number;
  override_reason?: OverrideReason;
  override_note?: string;
}

export const getRecommendations = (id: number, signal?: AbortSignal) =>
  apiRequest<Recommendations>(`/shipments/${id}/recommendations/`, { signal });

export const assignRider = (id: number, input: AssignInput) =>
  apiRequest<ShipmentDetail>(`/shipments/${id}/assign/`, { method: 'POST', body: input });

export const startDelivery = (id: number) =>
  apiRequest<ShipmentDetail>(`/shipments/${id}/start/`, { method: 'POST' });

export const cancelShipment = (id: number) =>
  apiRequest<ShipmentDetail>(`/shipments/${id}/cancel/`, { method: 'POST' });

export const recordAttempt = (id: number, input: AttemptInput) =>
  apiRequest<Attempt>(`/shipments/${id}/attempts/`, { method: 'POST', body: input });

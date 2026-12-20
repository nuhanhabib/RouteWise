import type { Page } from '../api/members';
import type { Rider, ShipmentDetail, Zone } from '../api/delivery';

export const ZONES: Zone[] = [
  { id: 1, name: 'Dhanmondi', slug: 'dhanmondi', latitude: '23.74650', longitude: '90.37600' },
  { id: 2, name: 'Gulshan', slug: 'gulshan', latitude: '23.79250', longitude: '90.41580' },
];

export const RIDER: Rider = {
  id: 7,
  full_name: 'Shafiq Islam',
  phone: '01711000111',
  vehicle_type: 'motorbike',
  home_zone: { id: 2, name: 'Gulshan' },
  max_active_shipments: 10,
  active_load: 4,
  is_active: true,
  created_at: '2026-12-01T09:00:00Z',
};

export const SHIPMENT: ShipmentDetail = {
  id: 42,
  tracking_code: 'RW-ABCD2345',
  recipient_name: 'Nusrat Jahan',
  pickup_zone: { id: 2, name: 'Gulshan' },
  dropoff_zone: { id: 1, name: 'Dhanmondi' },
  distance_km: '8.8',
  promised_by: '2026-12-20T12:00:00Z',
  status: 'assigned',
  status_label: 'Assigned',
  rider: { id: 7, full_name: 'Shafiq Islam' },
  delivered_at: null,
  is_late: false,
  created_at: '2026-12-20T06:00:00Z',
  recipient_phone: '01812345678',
  delivery_address: 'House 12, Road 5, Dhanmondi',
  weight_kg: '1.00',
  assigned_at: '2026-12-20T06:10:00Z',
  created_by_email: 'dispatcher@gulshan.example.com',
  attempts: [],
};

export function page<T>(results: T[]): Page<T> {
  return { count: results.length, next: null, previous: null, results };
}

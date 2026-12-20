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
  risk: {
    score: 58,
    level: 'medium',
    factors: [
      {
        key: 'window',
        label: 'Promised window',
        weight: 25,
        intensity: 0.4,
        points: 10,
        explanation: '1 h 12 min to spare after about 48 min of travel.',
      },
      {
        key: 'congestion',
        label: 'Zone congestion',
        weight: 25,
        intensity: 0.9,
        points: 22.5,
        explanation: 'Heavy traffic expected in Dhanmondi around 18:00.',
      },
      {
        key: 'distance',
        label: 'Distance',
        weight: 20,
        intensity: 0.378,
        points: 7.6,
        explanation: '8.8 km route.',
      },
      {
        key: 'history',
        label: 'Rider history',
        weight: 15,
        intensity: 0.6,
        points: 9,
        explanation: '30 of 40 recent deliveries on time.',
      },
      {
        key: 'load',
        label: 'Rider load',
        weight: 15,
        intensity: 0.4,
        points: 6,
        explanation: 'Carrying 4 of 10 active shipments.',
      },
    ],
  },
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

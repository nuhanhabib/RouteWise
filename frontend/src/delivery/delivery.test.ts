import { describe, expect, it } from 'vitest';

import { isBdPhone, validateRider, validateShipment, type ShipmentForm } from '../validation';
import { allowedActions } from './labels';

const NOW = new Date('2026-12-20T10:00:00Z');
const VALID: ShipmentForm = {
  recipient_name: 'Nusrat',
  recipient_phone: '01812345678',
  delivery_address: 'Road 5',
  pickup_zone: 1,
  dropoff_zone: 2,
  promised_by: '2026-12-20T18:00:00Z',
  distance_km: '',
  weight_kg: '',
};

describe('isBdPhone', () => {
  it.each(['01712345678', '+8801712345678', '8801712345678', '017-1234-5678'])('accepts %s', (n) =>
    expect(isBdPhone(n)).toBe(true),
  );
  it.each(['0171234567', '01212345678', '12345', ''])('rejects %s', (n) =>
    expect(isBdPhone(n)).toBe(false),
  );
});

describe('validateShipment', () => {
  it('accepts a complete form', () => {
    expect(validateShipment(VALID, NOW)).toEqual({});
  });

  it('reports every missing or invalid field', () => {
    const errors = validateShipment(
      {
        ...VALID,
        recipient_name: ' ',
        recipient_phone: '123',
        delivery_address: '',
        pickup_zone: '',
        dropoff_zone: '',
        promised_by: '2026-12-20T09:00:00Z',
        distance_km: '0',
        weight_kg: '900',
      },
      NOW,
    );
    expect(Object.keys(errors).sort()).toEqual(
      [
        'delivery_address',
        'distance_km',
        'dropoff_zone',
        'pickup_zone',
        'promised_by',
        'recipient_name',
        'recipient_phone',
        'weight_kg',
      ].sort(),
    );
  });
});

describe('validateRider', () => {
  it('requires name, phone, zone and a sensible capacity', () => {
    expect(
      validateRider({
        full_name: '',
        phone: 'x',
        vehicle_type: 'bicycle',
        home_zone: '',
        max_active_shipments: 0,
      }),
    ).toEqual({
      full_name: "Enter the rider's name.",
      phone: 'Enter a Bangladeshi mobile number, for example 01712345678.',
      home_zone: 'Choose a home zone.',
      max_active_shipments: 'Enter a number from 1 to 60.',
    });
  });
});

describe('allowedActions', () => {
  it('matches the server-side state machine', () => {
    expect(allowedActions('pending')).toEqual({
      assign: true,
      start: false,
      recordAttempt: false,
      cancel: true,
    });
    expect(allowedActions('assigned')).toMatchObject({ start: true, cancel: true });
    expect(allowedActions('out_for_delivery')).toEqual({
      assign: false,
      start: false,
      recordAttempt: true,
      cancel: false,
    });
    expect(allowedActions('delivered')).toEqual({
      assign: false,
      start: false,
      recordAttempt: false,
      cancel: false,
    });
  });
});

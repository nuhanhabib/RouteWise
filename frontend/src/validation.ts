import { ApiError } from './api/client';
import type { RiderInput } from './api/delivery';
import type { NewMember } from './api/members';

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
export const MIN_PASSWORD_LENGTH = 10;

export interface LoginErrors {
  email?: string;
  password?: string;
}

export type MemberErrors = Partial<Record<keyof NewMember, string>>;

export function validateLogin(email: string, password: string): LoginErrors {
  const errors: LoginErrors = {};
  if (!email.trim()) errors.email = 'Enter your email address.';
  else if (!EMAIL_PATTERN.test(email.trim())) errors.email = 'Enter a valid email address.';
  if (!password) errors.password = 'Enter your password.';
  return errors;
}

export function validateMember(member: NewMember): MemberErrors {
  const errors: MemberErrors = {};
  if (!member.full_name.trim()) errors.full_name = 'Enter a name.';
  if (!EMAIL_PATTERN.test(member.email.trim())) errors.email = 'Enter a valid email address.';
  if (member.password.length < MIN_PASSWORD_LENGTH) {
    errors.password = `Use at least ${MIN_PASSWORD_LENGTH} characters.`;
  }
  return errors;
}

const BD_PHONE_PATTERN = /^(\+?88)?01[3-9]\d{8}$/;

export function isBdPhone(value: string): boolean {
  return BD_PHONE_PATTERN.test(value.replace(/[\s-]/g, ''));
}

export interface ShipmentForm {
  recipient_name: string;
  recipient_phone: string;
  delivery_address: string;
  pickup_zone: number | '';
  dropoff_zone: number | '';
  promised_by: string;
  distance_km: string;
  weight_kg: string;
}

export type ShipmentErrors = Partial<Record<keyof ShipmentForm, string>>;

export function validateShipment(form: ShipmentForm, now: Date = new Date()): ShipmentErrors {
  const errors: ShipmentErrors = {};
  if (!form.recipient_name.trim()) errors.recipient_name = "Enter the recipient's name.";
  if (!isBdPhone(form.recipient_phone)) {
    errors.recipient_phone = 'Enter a Bangladeshi mobile number, for example 01712345678.';
  }
  if (!form.delivery_address.trim()) errors.delivery_address = 'Enter the delivery address.';
  if (form.pickup_zone === '') errors.pickup_zone = 'Choose a pickup zone.';
  if (form.dropoff_zone === '') errors.dropoff_zone = 'Choose a drop-off zone.';
  const promised = new Date(form.promised_by);
  if (!form.promised_by || Number.isNaN(promised.getTime())) {
    errors.promised_by = 'Choose the promised delivery time.';
  } else if (promised <= now) {
    errors.promised_by = 'The promised time must be in the future.';
  }
  if (form.distance_km && !(Number(form.distance_km) > 0 && Number(form.distance_km) <= 150)) {
    errors.distance_km = 'Enter a distance between 0.1 and 150 km, or leave it blank.';
  }
  if (form.weight_kg && !(Number(form.weight_kg) > 0 && Number(form.weight_kg) <= 500)) {
    errors.weight_kg = 'Enter a weight between 0.01 and 500 kg.';
  }
  return errors;
}

export type RiderForm = Omit<RiderInput, 'home_zone'> & { home_zone: number | '' };
export type RiderErrors = Partial<Record<keyof RiderForm, string>>;

export function validateRider(form: RiderForm): RiderErrors {
  const errors: RiderErrors = {};
  if (!form.full_name.trim()) errors.full_name = "Enter the rider's name.";
  if (!isBdPhone(form.phone)) {
    errors.phone = 'Enter a Bangladeshi mobile number, for example 01712345678.';
  }
  if (form.home_zone === '') errors.home_zone = 'Choose a home zone.';
  if (!(form.max_active_shipments >= 1 && form.max_active_shipments <= 60)) {
    errors.max_active_shipments = 'Enter a number from 1 to 60.';
  }
  return errors;
}

/** Pick the first server-side message for each form field the form knows about. */
export function serverFieldErrors<K extends string>(
  error: unknown,
  fields: readonly K[],
): Partial<Record<K, string>> {
  const found: Partial<Record<K, string>> = {};
  if (!(error instanceof ApiError)) return found;
  for (const field of fields) {
    const message = error.fieldErrors[field]?.[0];
    if (message) found[field] = message;
  }
  return found;
}

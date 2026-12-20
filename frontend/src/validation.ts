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

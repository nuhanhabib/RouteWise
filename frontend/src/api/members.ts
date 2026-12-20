import type { Role, User } from '../auth/types';
import { apiRequest } from './client';

export interface Page<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface NewMember {
  email: string;
  full_name: string;
  role: Role;
  password: string;
}

export interface MemberChanges {
  full_name?: string;
  role?: Role;
  is_active?: boolean;
}

export function listMembers(page: number, signal?: AbortSignal): Promise<Page<User>> {
  return apiRequest<Page<User>>(`/users/?page=${page}`, { signal });
}

export function createMember(member: NewMember): Promise<User> {
  return apiRequest<User>('/users/', { method: 'POST', body: member });
}

export function updateMember(id: number, changes: MemberChanges): Promise<User> {
  return apiRequest<User>(`/users/${id}/`, { method: 'PATCH', body: changes });
}

export interface AuditEntry {
  id: number;
  action: string;
  action_label: string;
  actor_email: string;
  target_type: string;
  target_id: string;
  target_label: string;
  changes: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}

export function listAuditLog(page: number, signal?: AbortSignal): Promise<Page<AuditEntry>> {
  return apiRequest<Page<AuditEntry>>(`/audit-logs/?page=${page}`, { signal });
}

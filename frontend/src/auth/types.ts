export type Role = 'admin' | 'dispatcher' | 'viewer';

export const ROLE_LABELS: Record<Role, string> = {
  admin: 'Admin',
  dispatcher: 'Dispatcher',
  viewer: 'Viewer',
};

export interface Organization {
  id: number;
  name: string;
  slug: string;
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  organization: Organization;
  date_joined: string;
  last_login: string | null;
}

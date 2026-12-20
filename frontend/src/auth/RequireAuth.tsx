import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router';

import { LoadingState } from '../components/LoadingState';
import { ForbiddenPage } from '../pages/ForbiddenPage';
import { useAuth } from './AuthContext';
import type { Role } from './types';

interface RequireAuthProps {
  children: ReactNode;
  /** When set, only these roles may see the page. The server enforces the same rule. */
  roles?: Role[];
}

export function RequireAuth({ children, roles }: RequireAuthProps) {
  const { status, hasRole } = useAuth();
  const location = useLocation();

  if (status === 'loading') return <LoadingState label="Checking your session" fullScreen />;
  if (status === 'anonymous') return <Navigate to="/login" replace state={{ from: location }} />;
  if (roles && !hasRole(...roles)) return <ForbiddenPage />;
  return children;
}

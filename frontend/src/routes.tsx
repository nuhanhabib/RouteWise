import type { RouteObject } from 'react-router';

import { RequireAuth } from './auth/RequireAuth';
import { AppLayout } from './layouts/AppLayout';
import { AnalyticsRoute } from './pages/AnalyticsRoute';
import { AuditLogPage } from './pages/AuditLogPage';
import { LoginPage } from './pages/LoginPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { OverviewPage } from './pages/OverviewPage';
import { RidersPage } from './pages/RidersPage';
import { ShipmentDetailPage } from './pages/ShipmentDetailPage';
import { ShipmentsPage } from './pages/ShipmentsPage';
import { TeamPage } from './pages/TeamPage';

export const routes: RouteObject[] = [
  { path: '/login', element: <LoginPage /> },
  {
    element: (
      <RequireAuth>
        <AppLayout />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <OverviewPage /> },
      { path: 'shipments', element: <ShipmentsPage /> },
      { path: 'shipments/:shipmentId', element: <ShipmentDetailPage /> },
      { path: 'riders', element: <RidersPage /> },
      {
        path: 'analytics',
        element: <AnalyticsRoute />,
      },
      {
        path: 'team',
        element: (
          <RequireAuth roles={['admin']}>
            <TeamPage />
          </RequireAuth>
        ),
      },
      {
        path: 'audit-log',
        element: (
          <RequireAuth roles={['admin']}>
            <AuditLogPage />
          </RequireAuth>
        ),
      },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
];

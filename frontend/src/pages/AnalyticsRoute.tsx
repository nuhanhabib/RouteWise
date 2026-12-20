import { lazy, Suspense } from 'react';

import { LoadingState } from '../components/LoadingState';

// Analytics pulls in the charting library, so it is downloaded only when opened.
const AnalyticsPage = lazy(() =>
  import('./AnalyticsPage').then((module) => ({ default: module.AnalyticsPage })),
);

export function AnalyticsRoute() {
  return (
    <Suspense fallback={<LoadingState label="Loading analytics" />}>
      <AnalyticsPage />
    </Suspense>
  );
}

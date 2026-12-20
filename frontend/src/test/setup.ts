import '@testing-library/jest-dom/vitest';
import { cleanup, configure } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

import { resetClientState } from '../api/client';

// Lazily loaded pages (Analytics pulls in the charting library) can take longer than the
// default one second to appear on a busy CI runner.
configure({ asyncUtilTimeout: 5000 });

afterEach(() => {
  cleanup();
  resetClientState();
});

// jsdom has no layout engine; the charts library measures its container with these.
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal('ResizeObserver', ResizeObserverStub);

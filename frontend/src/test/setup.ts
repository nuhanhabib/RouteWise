import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

import { resetClientState } from '../api/client';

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

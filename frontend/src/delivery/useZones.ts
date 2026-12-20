import { useQuery } from '@tanstack/react-query';

import { listZones } from '../api/delivery';

/** Zones are fixed reference data, so one fetch per session is enough. */
export function useZones() {
  return useQuery({
    queryKey: ['zones'],
    queryFn: ({ signal }) => listZones(signal),
    staleTime: Infinity,
  });
}

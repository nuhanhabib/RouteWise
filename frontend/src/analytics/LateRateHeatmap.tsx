import Box from '@mui/material/Box';
import Tooltip from '@mui/material/Tooltip';
import Typography from '@mui/material/Typography';

import type { AnalyticsSummary } from '../api/analytics';
import { HEAT_LEGEND, heatColor, percent } from './format';

interface LateRateHeatmapProps {
  cells: AnalyticsSummary['heatmap'];
  zones: { id: number; name: string }[];
}

/**
 * Late rate by drop-off zone (rows) and the Dhaka hour of the promised time (columns).
 *
 * Rendered as a real table so it is also the accessible data view: every cell carries
 * its numbers as text for screen readers and in a hover tooltip.
 */
export function LateRateHeatmap({ cells, zones }: LateRateHeatmapProps) {
  const byKey = new Map(cells.map((cell) => [`${cell.zone_id}:${cell.hour}`, cell]));
  const hours = activeHours(cells);
  const rows = zones.filter((zone) => cells.some((cell) => cell.zone_id === zone.id));

  if (rows.length === 0) {
    return <Typography color="text.secondary">No deliveries in this period.</Typography>;
  }

  return (
    <>
      <Box sx={{ overflowX: 'auto', position: 'relative' }}>
        <Box
          component="table"
          aria-label="Late rate by zone and promised hour"
          sx={{ borderCollapse: 'separate', borderSpacing: '2px', fontSize: '0.75rem' }}
        >
          <thead>
            <tr>
              <Box component="th" scope="col" sx={{ textAlign: 'left', pr: 1 }}>
                <Box component="span" sx={visuallyHidden}>
                  Zone
                </Box>
              </Box>
              {hours.map((hour) => (
                <Box
                  component="th"
                  scope="col"
                  key={hour}
                  sx={{ fontWeight: 500, color: 'text.secondary', minWidth: 32 }}
                >
                  {String(hour).padStart(2, '0')}
                </Box>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((zone) => (
              <tr key={zone.id}>
                <Box
                  component="th"
                  scope="row"
                  sx={{ textAlign: 'left', pr: 1.5, fontWeight: 500, whiteSpace: 'nowrap' }}
                >
                  {zone.name}
                </Box>
                {hours.map((hour) => {
                  const cell = byKey.get(`${zone.id}:${hour}`);
                  if (!cell || cell.late_rate === null) {
                    return (
                      <Box component="td" key={hour} sx={{ height: 28 }}>
                        <Box component="span" sx={visuallyHidden}>
                          No deliveries
                        </Box>
                      </Box>
                    );
                  }
                  const color = heatColor(cell.late_rate);
                  const description = `${zone.name}, ${String(hour).padStart(2, '0')}:00: ${cell.late} of ${cell.delivered} late (${percent(cell.late_rate)})${cell.small_sample ? ', small sample' : ''}`;
                  return (
                    <Tooltip key={hour} title={description} arrow>
                      <Box
                        component="td"
                        tabIndex={0}
                        aria-label={description}
                        sx={{
                          height: 28,
                          borderRadius: '4px',
                          textAlign: 'center',
                          bgcolor: color.background,
                          color: color.text,
                          fontVariantNumeric: 'tabular-nums',
                          // Too few deliveries to trust: hatch the cell instead of trusting its colour.
                          backgroundImage: cell.small_sample
                            ? 'repeating-linear-gradient(45deg, rgba(255,255,255,0.3) 0 2px, transparent 2px 7px)'
                            : undefined,
                          '&:focus-visible': {
                            outline: 2,
                            outlineColor: 'text.primary',
                            outlineStyle: 'solid',
                          },
                        }}
                      >
                        {Math.round(cell.late_rate * 100)}
                      </Box>
                    </Tooltip>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </Box>
      </Box>
      <Box
        component="ul"
        aria-label="Heatmap legend"
        sx={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: 2,
          listStyle: 'none',
          p: 0,
          m: 0,
          mt: 2,
          fontSize: '0.75rem',
          color: 'text.secondary',
        }}
      >
        {HEAT_LEGEND.map((item) => (
          <Box
            component="li"
            key={item.label}
            sx={{ display: 'flex', alignItems: 'center', gap: 0.75 }}
          >
            <Box sx={{ width: 14, height: 14, borderRadius: '3px', bgcolor: item.background }} />
            {item.label} late
          </Box>
        ))}
        <Box component="li" sx={{ display: 'flex', alignItems: 'center', gap: 0.75 }}>
          <Box
            sx={{
              width: 14,
              height: 14,
              borderRadius: '3px',
              bgcolor: '#338ced',
              backgroundImage:
                'repeating-linear-gradient(45deg, rgba(255,255,255,0.3) 0 2px, transparent 2px 7px)',
            }}
          />
          Fewer than 5 deliveries
        </Box>
      </Box>
    </>
  );
}

function activeHours(cells: AnalyticsSummary['heatmap']): number[] {
  if (cells.length === 0) return [];
  const present = cells.map((cell) => cell.hour);
  const first = Math.min(...present);
  const last = Math.max(...present);
  return Array.from({ length: last - first + 1 }, (_, index) => first + index);
}

// Pixel strings on purpose: in MUI's sx, a bare 1 means 100%.
const visuallyHidden = {
  position: 'absolute',
  width: '1px',
  height: '1px',
  margin: '-1px',
  padding: 0,
  border: 0,
  overflow: 'hidden',
  clip: 'rect(0 0 0 0)',
  whiteSpace: 'nowrap',
} as const;

import Box from '@mui/material/Box';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import LinearProgress from '@mui/material/LinearProgress';
import Stack from '@mui/material/Stack';
import Typography from '@mui/material/Typography';

import type { RiskDetail } from '../api/delivery';
import { RISK_COLORS, RISK_LABELS } from './labels';

/** Show how each factor contributed to the delay-risk score, largest first. */
export function RiskBreakdown({ risk }: { risk: RiskDetail }) {
  const factors = [...risk.factors].sort((a, b) => b.points - a.points);
  const color = RISK_COLORS[risk.level];

  return (
    <Card component="section" aria-labelledby="risk-heading">
      <CardContent>
        <Box
          sx={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', mb: 2 }}
        >
          <Typography id="risk-heading" variant="h2">
            Delay risk
          </Typography>
          <Box sx={{ textAlign: 'right' }}>
            <Typography
              component="p"
              sx={{ fontSize: '2rem', fontWeight: 700, lineHeight: 1, color: `${color}.main` }}
            >
              {risk.score}
              <Typography
                component="span"
                color="text.secondary"
                sx={{ fontSize: '1rem', ml: 0.5 }}
              >
                / 100
              </Typography>
            </Typography>
            <Typography variant="body2" sx={{ color: `${color}.main`, fontWeight: 600 }}>
              {RISK_LABELS[risk.level]} risk
            </Typography>
          </Box>
        </Box>

        <Stack component="ul" spacing={2} sx={{ listStyle: 'none', p: 0, m: 0 }}>
          {factors.map((factor) => (
            <Box component="li" key={factor.key}>
              <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 2 }}>
                <Typography variant="body2" sx={{ fontWeight: 600 }}>
                  {factor.label}
                </Typography>
                <Typography
                  variant="body2"
                  color="text.secondary"
                  sx={{ fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' }}
                >
                  {factor.points.toFixed(1)} of {factor.weight}
                </Typography>
              </Box>
              <LinearProgress
                variant="determinate"
                value={factor.intensity * 100}
                aria-label={`${factor.label}: ${factor.points.toFixed(1)} of ${factor.weight} points`}
                color={
                  factor.intensity >= 0.75
                    ? 'error'
                    : factor.intensity >= 0.4
                      ? 'warning'
                      : 'primary'
                }
                sx={{ my: 0.75, height: 6, borderRadius: 3 }}
              />
              <Typography variant="body2" color="text.secondary">
                {factor.explanation}
              </Typography>
            </Box>
          ))}
        </Stack>
        <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 2 }}>
          Each bar shows how strongly a factor applies; its points are its share of the 100-point
          score.
        </Typography>
      </CardContent>
    </Card>
  );
}

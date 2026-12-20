import FileDownloadOutlined from '@mui/icons-material/FileDownloadOutlined';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Grid from '@mui/material/Grid';
import MenuItem from '@mui/material/MenuItem';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import { BarChart } from '@mui/x-charts/BarChart';
import { LineChart } from '@mui/x-charts/LineChart';
import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query';
import { useMemo, useState, type ReactNode } from 'react';

import { downloadShipmentsCsv, getAnalytics, type AnalyticsSummary } from '../api/analytics';
import { ApiError } from '../api/client';
import { minutes, percent, periodFor, SERIES_COLOR } from '../analytics/format';
import { LateRateHeatmap } from '../analytics/LateRateHeatmap';
import { EmptyState } from '../components/EmptyState';
import { ErrorState } from '../components/ErrorState';
import { LoadingState } from '../components/LoadingState';
import { PageHeader } from '../components/PageHeader';

const RANGES = [7, 30, 90] as const;
type Range = (typeof RANGES)[number];

export function AnalyticsPage() {
  const [range, setRange] = useState<Range>(30);
  const period = useMemo(() => periodFor(range), [range]);

  const analytics = useQuery({
    queryKey: ['analytics', period],
    queryFn: ({ signal }) => getAnalytics(period, signal),
    placeholderData: keepPreviousData,
  });

  const exportCsv = useMutation({ mutationFn: () => downloadShipmentsCsv(period) });

  return (
    <>
      <PageHeader
        title="Analytics"
        description="How reliably deliveries arrive on time, where and when they slip, and why."
        actions={
          <Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}>
            <TextField
              select
              size="small"
              label="Period"
              value={range}
              onChange={(event) => setRange(Number(event.target.value) as Range)}
              sx={{ minWidth: 150 }}
            >
              {RANGES.map((days) => (
                <MenuItem key={days} value={days}>
                  Last {days} days
                </MenuItem>
              ))}
            </TextField>
            <Button
              variant="outlined"
              startIcon={<FileDownloadOutlined />}
              disabled={exportCsv.isPending}
              onClick={() => exportCsv.mutate()}
              sx={{ whiteSpace: 'nowrap' }}
            >
              {exportCsv.isPending ? 'Exporting' : 'Export CSV'}
            </Button>
          </Box>
        }
      />
      {exportCsv.isError && (
        <Alert severity="error" sx={{ mb: 2 }} onClose={() => exportCsv.reset()}>
          {exportCsv.error instanceof ApiError ? exportCsv.error.message : 'Could not export.'}
        </Alert>
      )}
      {renderBody()}
    </>
  );

  function renderBody() {
    if (analytics.isPending) return <LoadingState label="Loading analytics" />;
    if (analytics.isError) {
      return (
        <ErrorState message="Could not load analytics." onRetry={() => void analytics.refetch()} />
      );
    }
    const data = analytics.data;
    if (data.totals.delivered === 0 && data.totals.failed_attempts === 0) {
      return (
        <Card>
          <EmptyState
            title="No deliveries in this period"
            description="Analytics appear once shipments are delivered or attempts are recorded."
          />
        </Card>
      );
    }
    return <Dashboard data={data} />;
  }
}

function Dashboard({ data }: { data: AnalyticsSummary }) {
  const { totals, assignments } = data;
  const zonesWithDeliveries = data.by_zone
    .filter((zone) => zone.delivered > 0 && zone.on_time_rate !== null)
    .map((zone) => ({ ...zone, lateRate: 1 - (zone.on_time_rate ?? 0) }))
    .sort((a, b) => b.lateRate - a.lateRate);

  return (
    <Grid container spacing={3}>
      <Grid size={12} sx={{ minWidth: 0 }}>
        <Box
          sx={{
            display: 'grid',
            gap: 2,
            gridTemplateColumns: { xs: '1fr 1fr', md: 'repeat(5, 1fr)' },
          }}
        >
          <StatTile label="On-time rate" value={percent(totals.on_time_rate, 1)}>
            {totals.on_time} of {totals.delivered} delivered
          </StatTile>
          <StatTile label="Delivered" value={totals.delivered.toLocaleString('en')}>
            {totals.late} late
          </StatTile>
          <StatTile label="Average delay" value={minutes(totals.avg_delay_minutes)}>
            Late deliveries only
          </StatTile>
          <StatTile label="Failed attempts" value={totals.failed_attempts.toLocaleString('en')}>
            Recorded in this period
          </StatTile>
          <StatTile label="Override rate" value={percent(assignments.override_rate)}>
            {assignments.overrides} of {assignments.decisions} assignments
          </StatTile>
        </Box>
      </Grid>

      <Grid size={{ xs: 12, lg: 7 }} sx={{ minWidth: 0 }}>
        <ChartCard
          title="On-time rate by day"
          subtitle="Share of each day's deliveries that arrived on time."
        >
          <LineChart
            height={340}
            series={[
              {
                data: data.daily.map((day) =>
                  day.on_time_rate === null ? null : day.on_time_rate * 100,
                ),
                label: 'On-time rate',
                color: SERIES_COLOR,
                showMark: data.daily.length <= 31,
                valueFormatter: (value) =>
                  value === null ? 'No deliveries' : `${value.toFixed(1)}%`,
              },
            ]}
            xAxis={[
              {
                scaleType: 'point',
                data: data.daily.map((day) => day.date),
                valueFormatter: (value: string) => shortDate(value),
                tickLabelMinGap: 24,
              },
            ]}
            yAxis={[
              { min: 0, max: 100, valueFormatter: (value: number) => `${value}%`, width: 48 },
            ]}
            grid={{ horizontal: true }}
            hideLegend
            margin={{ left: 0, right: 16 }}
          />
        </ChartCard>
      </Grid>

      <Grid size={{ xs: 12, lg: 5 }} sx={{ minWidth: 0 }}>
        <ChartCard
          title="Late deliveries by zone"
          subtitle="Share of deliveries to each zone that arrived late."
        >
          {zonesWithDeliveries.length === 0 ? (
            <Typography color="text.secondary">No deliveries in this period.</Typography>
          ) : (
            <BarChart
              height={Math.max(200, zonesWithDeliveries.length * 30 + 40)}
              layout="horizontal"
              borderRadius={4}
              series={[
                {
                  data: zonesWithDeliveries.map((zone) => zone.lateRate * 100),
                  label: 'Late',
                  color: SERIES_COLOR,
                  valueFormatter: (value, { dataIndex }) => {
                    const zone = zonesWithDeliveries[dataIndex];
                    return zone && value !== null
                      ? `${value.toFixed(1)}% (${zone.late} of ${zone.delivered}), average delay ${minutes(zone.avg_delay_minutes)}`
                      : '';
                  },
                },
              ]}
              yAxis={[
                {
                  scaleType: 'band',
                  data: zonesWithDeliveries.map((zone) => zone.zone.name),
                  width: 100,
                },
              ]}
              xAxis={[{ min: 0, valueFormatter: (value: number) => `${value}%` }]}
              grid={{ vertical: true }}
              hideLegend
              margin={{ right: 16 }}
            />
          )}
        </ChartCard>
      </Grid>

      <Grid size={12} sx={{ minWidth: 0 }}>
        <ChartCard
          title="Late rate by zone and hour"
          subtitle="Each cell is the percentage of deliveries to that zone, promised for that hour of the day (Dhaka time), that arrived late."
        >
          <LateRateHeatmap cells={data.heatmap} zones={data.by_zone.map((zone) => zone.zone)} />
        </ChartCard>
      </Grid>

      <Grid size={{ xs: 12, lg: 7 }} sx={{ minWidth: 0 }}>
        <ChartCard
          title="Top delay reasons"
          subtitle="Why delivery attempts failed in this period."
        >
          {data.delay_reasons.length === 0 ? (
            <Typography color="text.secondary">No failed attempts in this period.</Typography>
          ) : (
            <BarChart
              height={Math.max(180, data.delay_reasons.length * 34 + 40)}
              layout="horizontal"
              borderRadius={4}
              series={[
                {
                  data: data.delay_reasons.map((reason) => reason.count),
                  label: 'Failed attempts',
                  color: SERIES_COLOR,
                  valueFormatter: (value, { dataIndex }) =>
                    `${value ?? 0} attempts (${percent(data.delay_reasons[dataIndex]?.share ?? null)})`,
                },
              ]}
              yAxis={[
                {
                  scaleType: 'band',
                  data: data.delay_reasons.map((reason) => reason.label),
                  width: 190,
                },
              ]}
              xAxis={[{ min: 0, tickMinStep: 1 }]}
              grid={{ vertical: true }}
              hideLegend
              margin={{ right: 16 }}
            />
          )}
        </ChartCard>
      </Grid>

      <Grid size={{ xs: 12, lg: 5 }} sx={{ minWidth: 0 }}>
        <ChartCard
          title="Recommendations versus overrides"
          subtitle="On-time rate of delivered shipments, by how their rider was chosen."
        >
          <Box sx={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 2 }}>
            <StatTile
              label="Recommended rider"
              value={percent(assignments.on_time_rate_when_accepted, 1)}
            >
              {assignments.decisions - assignments.overrides} assignments
            </StatTile>
            <StatTile
              label="Overridden"
              value={percent(assignments.on_time_rate_when_overridden, 1)}
            >
              {assignments.overrides} assignments
            </StatTile>
          </Box>
          <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>
            Override reasons are listed in the audit log.
          </Typography>
        </ChartCard>
      </Grid>
    </Grid>
  );
}

function StatTile({
  label,
  value,
  children,
}: {
  label: string;
  value: string;
  children: ReactNode;
}) {
  return (
    <Card>
      <CardContent>
        <Typography variant="body2" color="text.secondary">
          {label}
        </Typography>
        <Typography
          component="p"
          sx={{
            fontSize: '1.75rem',
            fontWeight: 700,
            lineHeight: 1.2,
            my: 0.5,
            fontVariantNumeric: 'tabular-nums',
          }}
        >
          {value}
        </Typography>
        <Typography variant="caption" color="text.secondary">
          {children}
        </Typography>
      </CardContent>
    </Card>
  );
}

function ChartCard({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
}) {
  return (
    <Card component="section" aria-label={title} sx={{ height: '100%' }}>
      <CardContent>
        <Typography variant="h2">{title}</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          {subtitle}
        </Typography>
        {children}
      </CardContent>
    </Card>
  );
}

function shortDate(iso: string): string {
  const [, month, day] = iso.split('-').map(Number);
  return new Date(Date.UTC(2000, (month ?? 1) - 1, day ?? 1)).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    timeZone: 'UTC',
  });
}

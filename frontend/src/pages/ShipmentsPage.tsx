import AddOutlined from '@mui/icons-material/AddOutlined';
import SearchOutlined from '@mui/icons-material/SearchOutlined';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import InputAdornment from '@mui/material/InputAdornment';
import Link from '@mui/material/Link';
import MenuItem from '@mui/material/MenuItem';
import Table from '@mui/material/Table';
import TableBody from '@mui/material/TableBody';
import TableCell from '@mui/material/TableCell';
import TableContainer from '@mui/material/TableContainer';
import TableHead from '@mui/material/TableHead';
import TablePagination from '@mui/material/TablePagination';
import TableRow from '@mui/material/TableRow';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { Link as RouterLink, useNavigate } from 'react-router';

import { listShipments, type ShipmentFilters, type ShipmentStatus } from '../api/delivery';
import { useAuth } from '../auth/AuthContext';
import { EmptyState } from '../components/EmptyState';
import { ErrorState } from '../components/ErrorState';
import { LoadingState } from '../components/LoadingState';
import { PageHeader } from '../components/PageHeader';
import { STATUS_LABELS } from '../delivery/labels';
import { RiskBadge } from '../delivery/RiskBadge';
import { StatusChip } from '../delivery/StatusChip';
import { useZones } from '../delivery/useZones';
import { formatDateTime } from '../format';
import { NewShipmentDialog } from './NewShipmentDialog';

const PAGE_SIZE = 25;
const STATUSES = Object.keys(STATUS_LABELS) as ShipmentStatus[];

export function ShipmentsPage() {
  const { hasRole } = useAuth();
  const canWrite = hasRole('admin', 'dispatcher');
  const navigate = useNavigate();
  const zones = useZones();

  const [filters, setFilters] = useState<ShipmentFilters>({ page: 1, status: '', dropoffZone: '' });
  const [searchText, setSearchText] = useState('');
  const [dialogOpen, setDialogOpen] = useState(false);

  const shipments = useQuery({
    queryKey: ['shipments', filters],
    queryFn: ({ signal }) => listShipments(filters, signal),
    placeholderData: keepPreviousData,
  });

  function update(changes: Partial<ShipmentFilters>) {
    setFilters((current) => ({ ...current, ...changes, page: changes.page ?? 1 }));
  }

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    update({ search: searchText.trim() });
  }

  const hasFilters = Boolean(filters.status || filters.dropoffZone || filters.search);

  function renderBody() {
    if (shipments.isPending) return <LoadingState label="Loading shipments" />;
    if (shipments.isError) {
      return (
        <ErrorState message="Could not load shipments." onRetry={() => void shipments.refetch()} />
      );
    }
    if (shipments.data.results.length === 0) {
      return hasFilters ? (
        <EmptyState title="No shipments match these filters" />
      ) : (
        <EmptyState
          title="No shipments yet"
          description={canWrite ? 'Create the first shipment to get started.' : undefined}
        />
      );
    }
    return (
      <>
        <TableContainer>
          <Table aria-label="Shipments">
            <TableHead>
              <TableRow>
                <TableCell>Tracking</TableCell>
                <TableCell>Recipient</TableCell>
                <TableCell>Route</TableCell>
                <TableCell>Promised by</TableCell>
                <TableCell>Rider</TableCell>
                <TableCell>Status</TableCell>
                <TableCell>Delay risk</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {shipments.data.results.map((shipment) => (
                <TableRow
                  key={shipment.id}
                  hover
                  sx={{ cursor: 'pointer' }}
                  onClick={() => void navigate(`/shipments/${shipment.id}`)}
                >
                  <TableCell>
                    <Link
                      component={RouterLink}
                      to={`/shipments/${shipment.id}`}
                      underline="hover"
                      sx={{ fontWeight: 600, fontFamily: 'monospace' }}
                      onClick={(event) => event.stopPropagation()}
                    >
                      {shipment.tracking_code}
                    </Link>
                  </TableCell>
                  <TableCell>{shipment.recipient_name}</TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>
                    {shipment.pickup_zone.name} to {shipment.dropoff_zone.name}
                    <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
                      {shipment.distance_km} km
                    </Typography>
                  </TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>
                    {formatDateTime(shipment.promised_by)}
                    {shipment.is_late && (
                      <Typography variant="caption" color="error" sx={{ display: 'block' }}>
                        Delivered late
                      </Typography>
                    )}
                  </TableCell>
                  <TableCell>
                    {shipment.rider?.full_name ?? (
                      <Typography variant="body2" color="text.secondary">
                        Unassigned
                      </Typography>
                    )}
                  </TableCell>
                  <TableCell>
                    <StatusChip status={shipment.status} />
                  </TableCell>
                  <TableCell>
                    {shipment.risk ? (
                      <RiskBadge risk={shipment.risk} />
                    ) : (
                      <Typography variant="body2" color="text.secondary" aria-label="Not scored">
                        &ndash;
                      </Typography>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
        <TablePagination
          component="div"
          count={shipments.data.count}
          page={filters.page - 1}
          rowsPerPage={PAGE_SIZE}
          rowsPerPageOptions={[PAGE_SIZE]}
          onPageChange={(_event, next) => update({ page: next + 1 })}
        />
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Shipments"
        description="Track every parcel from creation to delivery."
        actions={
          canWrite && (
            <Button
              variant="contained"
              startIcon={<AddOutlined />}
              onClick={() => setDialogOpen(true)}
            >
              New shipment
            </Button>
          )
        }
      />

      <Box
        sx={{
          display: 'grid',
          gap: 2,
          gridTemplateColumns: { xs: '1fr', sm: '2fr 1fr 1fr' },
          mb: 2,
        }}
      >
        <Box component="form" onSubmit={handleSearch} role="search">
          <TextField
            size="small"
            label="Search"
            placeholder="Tracking code or recipient"
            value={searchText}
            onChange={(event) => setSearchText(event.target.value)}
            onBlur={() => update({ search: searchText.trim() })}
            slotProps={{
              input: {
                startAdornment: (
                  <InputAdornment position="start">
                    <SearchOutlined fontSize="small" />
                  </InputAdornment>
                ),
              },
            }}
          />
        </Box>
        <TextField
          select
          size="small"
          label="Status"
          value={filters.status ?? ''}
          onChange={(event) => update({ status: event.target.value as ShipmentStatus | '' })}
        >
          <MenuItem value="">All statuses</MenuItem>
          {STATUSES.map((status) => (
            <MenuItem key={status} value={status}>
              {STATUS_LABELS[status]}
            </MenuItem>
          ))}
        </TextField>
        <TextField
          select
          size="small"
          label="Drop-off zone"
          value={filters.dropoffZone ?? ''}
          onChange={(event) =>
            update({ dropoffZone: event.target.value === '' ? '' : Number(event.target.value) })
          }
        >
          <MenuItem value="">All zones</MenuItem>
          {(zones.data ?? []).map((zone) => (
            <MenuItem key={zone.id} value={zone.id}>
              {zone.name}
            </MenuItem>
          ))}
        </TextField>
      </Box>

      <Card>{renderBody()}</Card>

      {canWrite && (
        <NewShipmentDialog
          open={dialogOpen}
          onClose={() => setDialogOpen(false)}
          onCreated={(shipment) => void navigate(`/shipments/${shipment.id}`)}
        />
      )}
    </>
  );
}

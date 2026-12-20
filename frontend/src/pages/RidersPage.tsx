import AddOutlined from '@mui/icons-material/AddOutlined';
import EditOutlined from '@mui/icons-material/EditOutlined';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import Chip from '@mui/material/Chip';
import FormControlLabel from '@mui/material/FormControlLabel';
import IconButton from '@mui/material/IconButton';
import LinearProgress from '@mui/material/LinearProgress';
import Switch from '@mui/material/Switch';
import Table from '@mui/material/Table';
import TableBody from '@mui/material/TableBody';
import TableCell from '@mui/material/TableCell';
import TableContainer from '@mui/material/TableContainer';
import TableHead from '@mui/material/TableHead';
import TablePagination from '@mui/material/TablePagination';
import TableRow from '@mui/material/TableRow';
import Tooltip from '@mui/material/Tooltip';
import Typography from '@mui/material/Typography';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { listRiders, type Rider } from '../api/delivery';
import { useAuth } from '../auth/AuthContext';
import { EmptyState } from '../components/EmptyState';
import { ErrorState } from '../components/ErrorState';
import { LoadingState } from '../components/LoadingState';
import { PageHeader } from '../components/PageHeader';
import { VEHICLE_LABELS } from '../delivery/labels';
import { RiderDialog } from './RiderDialog';

const PAGE_SIZE = 25;

export function RidersPage() {
  const { hasRole } = useAuth();
  const canWrite = hasRole('admin', 'dispatcher');
  const [page, setPage] = useState(0);
  const [activeOnly, setActiveOnly] = useState(true);
  const [editing, setEditing] = useState<Rider | 'new' | null>(null);

  const riders = useQuery({
    queryKey: ['riders', { page, activeOnly }],
    queryFn: ({ signal }) =>
      listRiders({ page: page + 1, active: activeOnly ? true : undefined }, signal),
    placeholderData: keepPreviousData,
  });

  function renderBody() {
    if (riders.isPending) return <LoadingState label="Loading riders" />;
    if (riders.isError) {
      return <ErrorState message="Could not load riders." onRetry={() => void riders.refetch()} />;
    }
    if (riders.data.results.length === 0) {
      return (
        <EmptyState
          title={activeOnly ? 'No active riders' : 'No riders yet'}
          description={canWrite ? 'Add riders so shipments can be assigned.' : undefined}
        />
      );
    }
    return (
      <>
        <TableContainer>
          <Table aria-label="Riders">
            <TableHead>
              <TableRow>
                <TableCell>Name</TableCell>
                <TableCell>Phone</TableCell>
                <TableCell>Vehicle</TableCell>
                <TableCell>Home zone</TableCell>
                <TableCell sx={{ minWidth: 140 }}>Current load</TableCell>
                <TableCell>Status</TableCell>
                {canWrite && <TableCell align="right">Edit</TableCell>}
              </TableRow>
            </TableHead>
            <TableBody>
              {riders.data.results.map((rider) => {
                const loadPercent = Math.min(
                  100,
                  (rider.active_load / rider.max_active_shipments) * 100,
                );
                return (
                  <TableRow key={rider.id} hover>
                    <TableCell sx={{ fontWeight: 600 }}>{rider.full_name}</TableCell>
                    <TableCell>{rider.phone}</TableCell>
                    <TableCell>{VEHICLE_LABELS[rider.vehicle_type]}</TableCell>
                    <TableCell>{rider.home_zone.name}</TableCell>
                    <TableCell>
                      <Typography variant="body2">
                        {rider.active_load} of {rider.max_active_shipments}
                      </Typography>
                      <LinearProgress
                        variant="determinate"
                        value={loadPercent}
                        color={loadPercent >= 100 ? 'error' : 'primary'}
                        aria-label={`${rider.full_name} load`}
                        sx={{ mt: 0.5, height: 6, borderRadius: 3 }}
                      />
                    </TableCell>
                    <TableCell>
                      {rider.is_active ? (
                        <Chip size="small" label="Active" color="success" variant="outlined" />
                      ) : (
                        <Chip size="small" label="Inactive" variant="outlined" />
                      )}
                    </TableCell>
                    {canWrite && (
                      <TableCell align="right">
                        <Tooltip title="Edit rider">
                          <IconButton
                            aria-label={`Edit ${rider.full_name}`}
                            onClick={() => setEditing(rider)}
                          >
                            <EditOutlined fontSize="small" />
                          </IconButton>
                        </Tooltip>
                      </TableCell>
                    )}
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </TableContainer>
        <TablePagination
          component="div"
          count={riders.data.count}
          page={page}
          rowsPerPage={PAGE_SIZE}
          rowsPerPageOptions={[PAGE_SIZE]}
          onPageChange={(_event, next) => setPage(next)}
        />
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Riders"
        description="Who is on the team, where they are based and how loaded they are."
        actions={
          canWrite && (
            <Button
              variant="contained"
              startIcon={<AddOutlined />}
              onClick={() => setEditing('new')}
            >
              Add rider
            </Button>
          )
        }
      />
      <Box sx={{ mb: 2 }}>
        <FormControlLabel
          control={
            <Switch
              checked={activeOnly}
              onChange={(event) => {
                setActiveOnly(event.target.checked);
                setPage(0);
              }}
            />
          }
          label="Active riders only"
        />
      </Box>
      <Card>{renderBody()}</Card>
      {canWrite && (
        <RiderDialog
          rider={editing === 'new' ? null : editing}
          open={editing !== null}
          onClose={() => setEditing(null)}
        />
      )}
    </>
  );
}

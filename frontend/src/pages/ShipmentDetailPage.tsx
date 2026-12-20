import ArrowBackOutlined from '@mui/icons-material/ArrowBackOutlined';
import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogContentText from '@mui/material/DialogContentText';
import DialogTitle from '@mui/material/DialogTitle';
import Divider from '@mui/material/Divider';
import Grid from '@mui/material/Grid';
import List from '@mui/material/List';
import ListItem from '@mui/material/ListItem';
import ListItemText from '@mui/material/ListItemText';
import Typography from '@mui/material/Typography';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { Link as RouterLink, useParams } from 'react-router';

import { ApiError } from '../api/client';
import { cancelShipment, getShipment, startDelivery, type ShipmentDetail } from '../api/delivery';
import { useAuth } from '../auth/AuthContext';
import { ErrorState } from '../components/ErrorState';
import { LoadingState } from '../components/LoadingState';
import { allowedActions } from '../delivery/labels';
import { RiskBreakdown } from '../delivery/RiskBreakdown';
import { StatusChip } from '../delivery/StatusChip';
import { formatDateTime } from '../format';
import { AssignRiderDialog } from './AssignRiderDialog';
import { NotFoundPage } from './NotFoundPage';
import { RecordAttemptDialog } from './RecordAttemptDialog';

type OpenDialog = 'assign' | 'attempt' | 'cancel' | null;

export function ShipmentDetailPage() {
  const { shipmentId } = useParams();
  const id = Number(shipmentId);
  const { hasRole } = useAuth();
  const canWrite = hasRole('admin', 'dispatcher');
  const queryClient = useQueryClient();
  const [dialog, setDialog] = useState<OpenDialog>(null);

  const shipment = useQuery({
    queryKey: ['shipment', id],
    queryFn: ({ signal }) => getShipment(id, signal),
    enabled: Number.isInteger(id) && id > 0,
  });

  function applyUpdate(updated: ShipmentDetail) {
    queryClient.setQueryData(['shipment', id], updated);
    void queryClient.invalidateQueries({ queryKey: ['shipments'] });
    void queryClient.invalidateQueries({ queryKey: ['riders'] });
    void queryClient.invalidateQueries({ queryKey: ['recommendations'] });
  }

  const start = useMutation({ mutationFn: () => startDelivery(id), onSuccess: applyUpdate });
  const cancel = useMutation({
    mutationFn: () => cancelShipment(id),
    onSuccess: (updated) => {
      setDialog(null);
      applyUpdate(updated);
    },
  });

  if (!Number.isInteger(id) || id <= 0) return <NotFoundPage />;
  if (shipment.isPending) return <LoadingState label="Loading shipment" />;
  if (shipment.isError) {
    if (shipment.error instanceof ApiError && shipment.error.status === 404) {
      return <NotFoundPage />;
    }
    return (
      <ErrorState message="Could not load the shipment." onRetry={() => void shipment.refetch()} />
    );
  }

  const data = shipment.data;
  const actions = allowedActions(data.status);
  const actionError = start.error ?? cancel.error;

  return (
    <>
      <Button
        component={RouterLink}
        to="/shipments"
        startIcon={<ArrowBackOutlined />}
        sx={{ mb: 2 }}
      >
        All shipments
      </Button>

      <Box
        sx={{
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 2,
          mb: 3,
        }}
      >
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
          <Typography variant="h1" sx={{ fontFamily: 'monospace' }}>
            {data.tracking_code}
          </Typography>
          <StatusChip status={data.status} />
        </Box>
        {canWrite && (
          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
            {actions.cancel && (
              <Button color="error" onClick={() => setDialog('cancel')}>
                Cancel shipment
              </Button>
            )}
            {actions.assign && (
              <Button
                variant={actions.start ? 'outlined' : 'contained'}
                onClick={() => setDialog('assign')}
              >
                {data.rider ? 'Reassign rider' : 'Assign rider'}
              </Button>
            )}
            {actions.start && (
              <Button variant="contained" disabled={start.isPending} onClick={() => start.mutate()}>
                Start delivery
              </Button>
            )}
            {actions.recordAttempt && (
              <Button variant="contained" onClick={() => setDialog('attempt')}>
                Record attempt
              </Button>
            )}
          </Box>
        )}
      </Box>

      {actionError && (
        <Alert severity="error" sx={{ mb: 2 }}>
          {actionError instanceof ApiError ? actionError.message : 'The action failed.'}
        </Alert>
      )}

      <Grid container spacing={3}>
        <Grid size={{ xs: 12, md: 7 }}>
          <Card>
            <CardContent>
              <Typography variant="h2" gutterBottom>
                Delivery
              </Typography>
              <Box component="dl" sx={detailGrid}>
                <Detail label="Recipient">{data.recipient_name}</Detail>
                <Detail label="Phone">{data.recipient_phone}</Detail>
                <Detail label="Address">{data.delivery_address}</Detail>
                <Detail label="Route">
                  {data.pickup_zone.name} to {data.dropoff_zone.name}
                </Detail>
                <Detail label="Distance">{data.distance_km} km</Detail>
                <Detail label="Weight">{data.weight_kg} kg</Detail>
                <Detail label="Promised by">{formatDateTime(data.promised_by)}</Detail>
                {data.delivered_at && (
                  <Detail label="Delivered">
                    {formatDateTime(data.delivered_at)}
                    {data.is_late && (
                      <Typography component="span" color="error" sx={{ ml: 1 }}>
                        (late)
                      </Typography>
                    )}
                  </Detail>
                )}
                <Detail label="Rider">{data.rider?.full_name ?? 'Unassigned'}</Detail>
                <Detail label="Created">
                  {formatDateTime(data.created_at)}
                  {data.created_by_email && ` by ${data.created_by_email}`}
                </Detail>
              </Box>
            </CardContent>
          </Card>
        </Grid>
        <Grid size={{ xs: 12, md: 5 }} sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
          {data.risk && <RiskBreakdown risk={data.risk} />}
          <Card>
            <CardContent>
              <Typography variant="h2" gutterBottom>
                Delivery attempts
              </Typography>
              {data.attempts.length === 0 ? (
                <Typography color="text.secondary">No attempts recorded yet.</Typography>
              ) : (
                <List disablePadding aria-label="Delivery attempts">
                  {data.attempts.map((attempt, index) => (
                    <Box key={attempt.id}>
                      {index > 0 && <Divider component="li" />}
                      <ListItem disableGutters>
                        <ListItemText
                          primary={
                            attempt.outcome === 'delivered'
                              ? 'Delivered'
                              : `Failed: ${attempt.failure_reason_label}`
                          }
                          secondary={
                            <>
                              {formatDateTime(attempt.attempted_at)} by {attempt.rider.full_name}
                              {attempt.notes && (
                                <Typography
                                  component="span"
                                  variant="body2"
                                  sx={{ display: 'block' }}
                                >
                                  {attempt.notes}
                                </Typography>
                              )}
                            </>
                          }
                          slotProps={{
                            primary: {
                              color:
                                attempt.outcome === 'delivered' ? 'success.main' : 'error.main',
                              sx: { fontWeight: 600 },
                            },
                          }}
                        />
                      </ListItem>
                    </Box>
                  ))}
                </List>
              )}
            </CardContent>
          </Card>
        </Grid>
      </Grid>

      {canWrite && (
        <>
          <AssignRiderDialog
            open={dialog === 'assign'}
            shipment={data}
            onClose={() => setDialog(null)}
            onAssigned={(updated) => {
              setDialog(null);
              applyUpdate(updated);
            }}
          />
          <RecordAttemptDialog
            open={dialog === 'attempt'}
            shipmentId={data.id}
            onClose={() => setDialog(null)}
            onRecorded={() => {
              setDialog(null);
              void queryClient.invalidateQueries({ queryKey: ['shipment', id] });
              void queryClient.invalidateQueries({ queryKey: ['shipments'] });
            }}
          />
          <Dialog open={dialog === 'cancel'} onClose={() => setDialog(null)}>
            <DialogTitle>Cancel this shipment?</DialogTitle>
            <DialogContent>
              <DialogContentText>
                {data.tracking_code} will be marked as cancelled and can no longer be assigned or
                delivered. This cannot be undone.
              </DialogContentText>
            </DialogContent>
            <DialogActions sx={{ px: 3, pb: 2 }}>
              <Button onClick={() => setDialog(null)}>Keep shipment</Button>
              <Button
                color="error"
                variant="contained"
                disabled={cancel.isPending}
                onClick={() => cancel.mutate()}
              >
                Cancel shipment
              </Button>
            </DialogActions>
          </Dialog>
        </>
      )}
    </>
  );
}

const detailGrid = {
  display: 'grid',
  gridTemplateColumns: { xs: '1fr', sm: '140px 1fr' },
  columnGap: 2,
  rowGap: { xs: 0.25, sm: 1.25 },
  m: 0,
  '& dt': { color: 'text.secondary', mt: { xs: 1, sm: 0 } },
  '& dd': { m: 0 },
};

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <>
      <Typography component="dt" variant="body2">
        {label}
      </Typography>
      <Typography component="dd" variant="body2">
        {children}
      </Typography>
    </>
  );
}

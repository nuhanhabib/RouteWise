import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogContentText from '@mui/material/DialogContentText';
import DialogTitle from '@mui/material/DialogTitle';
import MenuItem from '@mui/material/MenuItem';
import TextField from '@mui/material/TextField';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { ApiError } from '../api/client';
import { assignRider, listRiders, type ShipmentDetail } from '../api/delivery';

interface AssignRiderDialogProps {
  open: boolean;
  shipment: ShipmentDetail;
  onClose: () => void;
  onAssigned: (shipment: ShipmentDetail) => void;
}

export function AssignRiderDialog({ open, shipment, onClose, onAssigned }: AssignRiderDialogProps) {
  const [riderId, setRiderId] = useState<number | ''>('');
  const [touched, setTouched] = useState(false);

  // Ranked recommendations replace this plain list in the rider-assignment phase.
  const riders = useQuery({
    queryKey: ['riders', 'active-all'],
    queryFn: ({ signal }) => listRiders({ active: true, pageSize: 100 }, signal),
    enabled: open,
  });

  const assign = useMutation({
    mutationFn: (rider: number) => assignRider(shipment.id, rider),
    onSuccess: (updated) => {
      setRiderId('');
      setTouched(false);
      onAssigned(updated);
    },
  });

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setTouched(true);
    if (riderId !== '') assign.mutate(riderId);
  }

  function handleClose() {
    if (assign.isPending) return;
    assign.reset();
    setTouched(false);
    onClose();
  }

  // The current rider is offered again after a failed attempt, so they can retry.
  const options = (riders.data?.results ?? []).filter(
    (rider) => shipment.status === 'failed' || rider.id !== shipment.rider?.id,
  );
  const missing = touched && riderId === '';

  return (
    <Dialog open={open} onClose={handleClose} fullWidth maxWidth="sm">
      <form noValidate onSubmit={handleSubmit} aria-label="Assign rider">
        <DialogTitle>{shipment.rider ? 'Reassign rider' : 'Assign rider'}</DialogTitle>
        <DialogContent>
          <DialogContentText sx={{ mb: 2 }}>
            {shipment.tracking_code}: {shipment.pickup_zone.name} to {shipment.dropoff_zone.name}
          </DialogContentText>
          {assign.isError && (
            <Alert severity="error" role="alert" sx={{ mb: 2 }}>
              {assign.error instanceof ApiError
                ? (assign.error.fieldErrors.rider?.[0] ?? assign.error.message)
                : 'Could not assign the rider.'}
            </Alert>
          )}
          <TextField
            select
            label="Rider"
            required
            value={riderId}
            disabled={riders.isPending}
            onChange={(event) => setRiderId(Number(event.target.value))}
            error={missing}
            helperText={
              missing
                ? 'Choose a rider.'
                : riders.isPending
                  ? 'Loading riders'
                  : options.length === 0
                    ? 'No other active riders.'
                    : ' '
            }
          >
            {options.map((rider) => {
              const full = rider.active_load >= rider.max_active_shipments;
              return (
                <MenuItem key={rider.id} value={rider.id} disabled={full}>
                  {rider.full_name} ({rider.home_zone.name}, {rider.active_load}/
                  {rider.max_active_shipments} active{full ? ', at capacity' : ''})
                </MenuItem>
              );
            })}
          </TextField>
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2 }}>
          <Button onClick={handleClose} disabled={assign.isPending}>
            Cancel
          </Button>
          <Button type="submit" variant="contained" disabled={assign.isPending}>
            {assign.isPending ? 'Assigning' : 'Assign'}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import InputAdornment from '@mui/material/InputAdornment';
import MenuItem from '@mui/material/MenuItem';
import TextField from '@mui/material/TextField';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { ApiError } from '../api/client';
import { createShipment, type ShipmentDetail } from '../api/delivery';
import { useZones } from '../delivery/useZones';
import { toDateTimeLocal } from '../format';
import {
  serverFieldErrors,
  validateShipment,
  type ShipmentErrors,
  type ShipmentForm,
} from '../validation';

const FIELDS = [
  'recipient_name',
  'recipient_phone',
  'delivery_address',
  'pickup_zone',
  'dropoff_zone',
  'promised_by',
  'distance_km',
  'weight_kg',
] as const;

function emptyForm(): ShipmentForm {
  const inThreeHours = new Date(Date.now() + 3 * 60 * 60 * 1000);
  inThreeHours.setMinutes(0, 0, 0);
  return {
    recipient_name: '',
    recipient_phone: '',
    delivery_address: '',
    pickup_zone: '',
    dropoff_zone: '',
    promised_by: toDateTimeLocal(inThreeHours),
    distance_km: '',
    weight_kg: '',
  };
}

interface NewShipmentDialogProps {
  open: boolean;
  onClose: () => void;
  onCreated: (shipment: ShipmentDetail) => void;
}

export function NewShipmentDialog({ open, onClose, onCreated }: NewShipmentDialogProps) {
  const queryClient = useQueryClient();
  const zones = useZones();
  const [form, setForm] = useState<ShipmentForm>(emptyForm);
  const [errors, setErrors] = useState<ShipmentErrors>({});

  const create = useMutation({
    mutationFn: createShipment,
    onSuccess: (shipment) => {
      void queryClient.invalidateQueries({ queryKey: ['shipments'] });
      setForm(emptyForm());
      onCreated(shipment);
    },
    onError: (error) => setErrors(serverFieldErrors(error, FIELDS)),
  });

  function set<K extends keyof ShipmentForm>(key: K, value: ShipmentForm[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = validateShipment(form);
    setErrors(found);
    if (Object.keys(found).length > 0 || form.pickup_zone === '' || form.dropoff_zone === '') {
      return;
    }
    create.mutate({
      recipient_name: form.recipient_name.trim(),
      recipient_phone: form.recipient_phone.trim(),
      delivery_address: form.delivery_address.trim(),
      pickup_zone: form.pickup_zone,
      dropoff_zone: form.dropoff_zone,
      promised_by: new Date(form.promised_by).toISOString(),
      ...(form.distance_km ? { distance_km: form.distance_km } : {}),
      ...(form.weight_kg ? { weight_kg: form.weight_kg } : {}),
    });
  }

  function handleClose() {
    if (create.isPending) return;
    setErrors({});
    create.reset();
    onClose();
  }

  const zoneOptions = (zones.data ?? []).map((zone) => (
    <MenuItem key={zone.id} value={zone.id}>
      {zone.name}
    </MenuItem>
  ));
  const showGeneralError = create.isError && Object.keys(errors).length === 0;

  return (
    <Dialog open={open} onClose={handleClose} fullWidth maxWidth="md">
      <form noValidate onSubmit={handleSubmit} aria-label="New shipment">
        <DialogTitle>New shipment</DialogTitle>
        <DialogContent>
          {showGeneralError && (
            <Alert severity="error" role="alert" sx={{ mb: 2 }}>
              {create.error instanceof ApiError
                ? create.error.message
                : 'Could not create the shipment.'}
            </Alert>
          )}
          <Box
            sx={{
              display: 'grid',
              columnGap: 2,
              rowGap: 1,
              pt: 1,
              gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' },
            }}
          >
            <TextField
              label="Recipient name"
              required
              autoFocus
              value={form.recipient_name}
              onChange={(event) => set('recipient_name', event.target.value)}
              error={Boolean(errors.recipient_name)}
              helperText={errors.recipient_name ?? ' '}
            />
            <TextField
              label="Recipient phone"
              required
              type="tel"
              placeholder="01712345678"
              value={form.recipient_phone}
              onChange={(event) => set('recipient_phone', event.target.value)}
              error={Boolean(errors.recipient_phone)}
              helperText={errors.recipient_phone ?? ' '}
            />
            <TextField
              label="Delivery address"
              required
              value={form.delivery_address}
              onChange={(event) => set('delivery_address', event.target.value)}
              error={Boolean(errors.delivery_address)}
              helperText={errors.delivery_address ?? ' '}
              sx={{ gridColumn: { sm: '1 / -1' } }}
            />
            <TextField
              select
              label="Pickup zone"
              required
              value={form.pickup_zone}
              onChange={(event) => set('pickup_zone', Number(event.target.value))}
              error={Boolean(errors.pickup_zone)}
              helperText={errors.pickup_zone ?? ' '}
            >
              {zoneOptions}
            </TextField>
            <TextField
              select
              label="Drop-off zone"
              required
              value={form.dropoff_zone}
              onChange={(event) => set('dropoff_zone', Number(event.target.value))}
              error={Boolean(errors.dropoff_zone)}
              helperText={errors.dropoff_zone ?? ' '}
            >
              {zoneOptions}
            </TextField>
            <TextField
              label="Promised by"
              type="datetime-local"
              required
              value={form.promised_by}
              onChange={(event) => set('promised_by', event.target.value)}
              error={Boolean(errors.promised_by)}
              helperText={errors.promised_by ?? ' '}
              slotProps={{ inputLabel: { shrink: true } }}
            />
            <Box sx={{ display: 'grid', gap: 2, gridTemplateColumns: '1fr 1fr' }}>
              <TextField
                label="Distance"
                type="number"
                value={form.distance_km}
                onChange={(event) => set('distance_km', event.target.value)}
                error={Boolean(errors.distance_km)}
                helperText={errors.distance_km ?? 'Blank to estimate'}
                slotProps={{
                  input: { endAdornment: <InputAdornment position="end">km</InputAdornment> },
                  htmlInput: { min: 0.1, max: 150, step: 0.1 },
                }}
              />
              <TextField
                label="Weight"
                type="number"
                value={form.weight_kg}
                onChange={(event) => set('weight_kg', event.target.value)}
                error={Boolean(errors.weight_kg)}
                helperText={errors.weight_kg ?? 'Default 1 kg'}
                slotProps={{
                  input: { endAdornment: <InputAdornment position="end">kg</InputAdornment> },
                  htmlInput: { min: 0.01, max: 500, step: 0.1 },
                }}
              />
            </Box>
          </Box>
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2 }}>
          <Button onClick={handleClose} disabled={create.isPending}>
            Cancel
          </Button>
          <Button type="submit" variant="contained" disabled={create.isPending}>
            {create.isPending ? 'Creating' : 'Create shipment'}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import FormControlLabel from '@mui/material/FormControlLabel';
import MenuItem from '@mui/material/MenuItem';
import Switch from '@mui/material/Switch';
import TextField from '@mui/material/TextField';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { ApiError } from '../api/client';
import { createRider, updateRider, type Rider, type VehicleType } from '../api/delivery';
import { VEHICLE_LABELS } from '../delivery/labels';
import { useZones } from '../delivery/useZones';
import { serverFieldErrors, validateRider, type RiderErrors, type RiderForm } from '../validation';

const FIELDS = ['full_name', 'phone', 'vehicle_type', 'home_zone', 'max_active_shipments'] as const;

function toForm(rider: Rider | null): RiderForm {
  return rider
    ? {
        full_name: rider.full_name,
        phone: rider.phone,
        vehicle_type: rider.vehicle_type,
        home_zone: rider.home_zone.id,
        max_active_shipments: rider.max_active_shipments,
        is_active: rider.is_active,
      }
    : {
        full_name: '',
        phone: '',
        vehicle_type: 'motorbike',
        home_zone: '',
        max_active_shipments: 15,
        is_active: true,
      };
}

interface RiderDialogProps {
  open: boolean;
  /** The rider to edit, or null to add a new one. */
  rider: Rider | null;
  onClose: () => void;
}

export function RiderDialog({ open, rider, onClose }: RiderDialogProps) {
  // Remount the form whenever a different rider is opened so it starts from their data.
  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      {open && <RiderFormBody key={rider?.id ?? 'new'} rider={rider} onClose={onClose} />}
    </Dialog>
  );
}

function RiderFormBody({ rider, onClose }: { rider: Rider | null; onClose: () => void }) {
  const queryClient = useQueryClient();
  const zones = useZones();
  const [form, setForm] = useState<RiderForm>(() => toForm(rider));
  const [errors, setErrors] = useState<RiderErrors>({});

  const save = useMutation({
    mutationFn: (input: RiderForm & { home_zone: number }) =>
      rider ? updateRider(rider.id, input) : createRider(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['riders'] });
      onClose();
    },
    onError: (error) => setErrors(serverFieldErrors(error, FIELDS)),
  });

  function set<K extends keyof RiderForm>(key: K, value: RiderForm[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = validateRider(form);
    setErrors(found);
    if (Object.keys(found).length > 0 || form.home_zone === '') return;
    save.mutate({ ...form, home_zone: form.home_zone, full_name: form.full_name.trim() });
  }

  const showGeneralError = save.isError && Object.keys(errors).length === 0;

  return (
    <form noValidate onSubmit={handleSubmit} aria-label={rider ? 'Edit rider' : 'Add rider'}>
      <DialogTitle>{rider ? `Edit ${rider.full_name}` : 'Add rider'}</DialogTitle>
      <DialogContent>
        {showGeneralError && (
          <Alert severity="error" role="alert" sx={{ mb: 2 }}>
            {save.error instanceof ApiError ? save.error.message : 'Could not save the rider.'}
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
            label="Full name"
            required
            autoFocus
            value={form.full_name}
            onChange={(event) => set('full_name', event.target.value)}
            error={Boolean(errors.full_name)}
            helperText={errors.full_name ?? ' '}
          />
          <TextField
            label="Phone"
            type="tel"
            required
            placeholder="01712345678"
            value={form.phone}
            onChange={(event) => set('phone', event.target.value)}
            error={Boolean(errors.phone)}
            helperText={errors.phone ?? ' '}
          />
          <TextField
            select
            label="Vehicle"
            value={form.vehicle_type}
            onChange={(event) => set('vehicle_type', event.target.value as VehicleType)}
            helperText=" "
          >
            {(Object.keys(VEHICLE_LABELS) as VehicleType[]).map((type) => (
              <MenuItem key={type} value={type}>
                {VEHICLE_LABELS[type]}
              </MenuItem>
            ))}
          </TextField>
          <TextField
            select
            label="Home zone"
            required
            value={form.home_zone}
            onChange={(event) => set('home_zone', Number(event.target.value))}
            error={Boolean(errors.home_zone)}
            helperText={errors.home_zone ?? ' '}
          >
            {(zones.data ?? []).map((zone) => (
              <MenuItem key={zone.id} value={zone.id}>
                {zone.name}
              </MenuItem>
            ))}
          </TextField>
          <TextField
            label="Maximum active shipments"
            type="number"
            required
            value={form.max_active_shipments}
            onChange={(event) => set('max_active_shipments', Number(event.target.value))}
            error={Boolean(errors.max_active_shipments)}
            helperText={errors.max_active_shipments ?? ' '}
            slotProps={{ htmlInput: { min: 1, max: 60 } }}
          />
          {rider && (
            <FormControlLabel
              control={
                <Switch
                  checked={form.is_active ?? true}
                  onChange={(event) => set('is_active', event.target.checked)}
                />
              }
              label="Active"
            />
          )}
        </Box>
      </DialogContent>
      <DialogActions sx={{ px: 3, pb: 2 }}>
        <Button onClick={onClose} disabled={save.isPending}>
          Cancel
        </Button>
        <Button type="submit" variant="contained" disabled={save.isPending}>
          {save.isPending ? 'Saving' : rider ? 'Save changes' : 'Add rider'}
        </Button>
      </DialogActions>
    </form>
  );
}

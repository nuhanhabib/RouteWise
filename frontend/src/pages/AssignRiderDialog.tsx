import Alert from '@mui/material/Alert';
import Box from '@mui/material/Box';
import Button from '@mui/material/Button';
import Chip from '@mui/material/Chip';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogContentText from '@mui/material/DialogContentText';
import DialogTitle from '@mui/material/DialogTitle';
import MenuItem from '@mui/material/MenuItem';
import Radio from '@mui/material/Radio';
import RadioGroup from '@mui/material/RadioGroup';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import Typography from '@mui/material/Typography';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { ApiError } from '../api/client';
import {
  assignRider,
  getRecommendations,
  type AssignInput,
  type OverrideReason,
  type RankedRider,
  type ShipmentDetail,
} from '../api/delivery';
import { ErrorState } from '../components/ErrorState';
import { LoadingState } from '../components/LoadingState';
import { OVERRIDE_REASON_LABELS } from '../delivery/labels';
import { RiskBadge } from '../delivery/RiskBadge';

const REASONS = Object.keys(OVERRIDE_REASON_LABELS) as OverrideReason[];

interface AssignRiderDialogProps {
  open: boolean;
  shipment: ShipmentDetail;
  onClose: () => void;
  onAssigned: (shipment: ShipmentDetail) => void;
}

export function AssignRiderDialog({ open, shipment, onClose, onAssigned }: AssignRiderDialogProps) {
  // Mount the body only while open so each opening starts fresh with new rankings.
  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="md">
      {open && <AssignRiderBody shipment={shipment} onClose={onClose} onAssigned={onAssigned} />}
    </Dialog>
  );
}

function AssignRiderBody({ shipment, onClose, onAssigned }: Omit<AssignRiderDialogProps, 'open'>) {
  const [selected, setSelected] = useState<number | null>(null);
  const [reason, setReason] = useState<OverrideReason | ''>('');
  const [note, setNote] = useState('');
  const [submitted, setSubmitted] = useState(false);

  const recommendations = useQuery({
    queryKey: ['recommendations', shipment.id],
    queryFn: ({ signal }) => getRecommendations(shipment.id, signal),
    staleTime: 0,
  });

  const assign = useMutation({
    mutationFn: (input: AssignInput) => assignRider(shipment.id, input),
    onSuccess: onAssigned,
  });

  const riders = recommendations.data?.riders ?? [];
  const top = riders[0];
  const chosenId = selected ?? top?.rider.id ?? null;
  const isOverride = top !== undefined && chosenId !== top.rider.id;
  const reasonMissing = isOverride && reason === '';

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitted(true);
    if (chosenId === null || reasonMissing) return;
    assign.mutate({
      rider: chosenId,
      ...(isOverride && reason ? { override_reason: reason } : {}),
      ...(isOverride && note.trim() ? { override_note: note.trim() } : {}),
    });
  }

  function renderRiders() {
    if (recommendations.isPending) return <LoadingState label="Ranking riders" />;
    if (recommendations.isError) {
      return (
        <ErrorState
          message={
            recommendations.error instanceof ApiError
              ? recommendations.error.message
              : 'Could not rank riders.'
          }
          onRetry={() => void recommendations.refetch()}
        />
      );
    }
    if (riders.length === 0) {
      return (
        <Alert severity="warning">
          No riders are available. Add riders or free up capacity before assigning.
        </Alert>
      );
    }
    return (
      <RadioGroup
        aria-label="Ranked riders"
        value={chosenId === null ? '' : String(chosenId)}
        onChange={(event) => setSelected(Number(event.target.value))}
      >
        <Stack spacing={1.5}>
          {riders.map((rider) => (
            <RiderOption key={rider.rider.id} rider={rider} checked={rider.rider.id === chosenId} />
          ))}
        </Stack>
      </RadioGroup>
    );
  }

  const unavailable = recommendations.data?.unavailable ?? 0;
  const serverError =
    assign.error instanceof ApiError
      ? (assign.error.fieldErrors.rider?.[0] ??
        assign.error.fieldErrors.override_reason?.[0] ??
        assign.error.message)
      : assign.isError
        ? 'Could not assign the rider.'
        : null;

  return (
    <form noValidate onSubmit={handleSubmit} aria-label="Assign rider">
      <DialogTitle>{shipment.rider ? 'Reassign rider' : 'Assign rider'}</DialogTitle>
      <DialogContent>
        <DialogContentText sx={{ mb: 2 }}>
          {shipment.tracking_code}: {shipment.pickup_zone.name} to {shipment.dropoff_zone.name}.
          Ranked by projected delay risk, distance from pickup and spare capacity.
        </DialogContentText>
        {serverError && (
          <Alert severity="error" role="alert" sx={{ mb: 2 }}>
            {serverError}
          </Alert>
        )}
        {renderRiders()}
        {unavailable > 0 && (
          <Typography variant="body2" color="text.secondary" sx={{ mt: 1.5 }}>
            {unavailable} {unavailable === 1 ? 'rider is' : 'riders are'} at capacity and not
            listed.
          </Typography>
        )}
        {isOverride && (
          <Box
            sx={{
              mt: 3,
              p: 2,
              borderRadius: 1,
              border: 1,
              borderColor: 'warning.main',
            }}
          >
            <Typography variant="body2" sx={{ fontWeight: 600, mb: 1.5 }}>
              You are choosing someone other than the recommended rider. The reason is recorded in
              the audit log.
            </Typography>
            <Box
              sx={{ display: 'grid', gap: 2, gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr' } }}
            >
              <TextField
                select
                size="small"
                label="Reason for override"
                required
                value={reason}
                onChange={(event) => setReason(event.target.value as OverrideReason)}
                error={submitted && reasonMissing}
                helperText={submitted && reasonMissing ? 'Choose a reason.' : ' '}
              >
                {REASONS.map((value) => (
                  <MenuItem key={value} value={value}>
                    {OVERRIDE_REASON_LABELS[value]}
                  </MenuItem>
                ))}
              </TextField>
              <TextField
                size="small"
                label="Note (optional)"
                value={note}
                onChange={(event) => setNote(event.target.value)}
                slotProps={{ htmlInput: { maxLength: 300 } }}
                helperText=" "
              />
            </Box>
          </Box>
        )}
      </DialogContent>
      <DialogActions sx={{ px: 3, pb: 2 }}>
        <Button onClick={onClose} disabled={assign.isPending}>
          Cancel
        </Button>
        <Button
          type="submit"
          variant="contained"
          color={isOverride ? 'warning' : 'primary'}
          disabled={assign.isPending || chosenId === null}
        >
          {assign.isPending
            ? 'Assigning'
            : isOverride
              ? 'Assign with override'
              : 'Assign recommended rider'}
        </Button>
      </DialogActions>
    </form>
  );
}

function RiderOption({ rider, checked }: { rider: RankedRider; checked: boolean }) {
  const labelId = `rider-option-${rider.rider.id}`;
  return (
    <Box
      component="label"
      sx={{
        display: 'grid',
        gridTemplateColumns: 'auto 1fr auto',
        gap: 1.5,
        alignItems: 'start',
        p: 1.5,
        border: 1,
        borderRadius: 1,
        borderColor: checked ? 'primary.main' : 'divider',
        bgcolor: checked ? 'action.hover' : 'background.paper',
        cursor: 'pointer',
      }}
    >
      <Radio
        value={String(rider.rider.id)}
        checked={checked}
        slotProps={{ input: { 'aria-labelledby': labelId } }}
        sx={{ p: 0.5 }}
      />
      <Box>
        <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 1 }}>
          <Typography id={labelId} sx={{ fontWeight: 600 }}>
            {rider.rank}. {rider.rider.full_name}
          </Typography>
          {rider.recommended && <Chip size="small" color="primary" label="Recommended" />}
          <RiskBadge risk={rider.projected_risk} />
        </Box>
        <Box component="ul" sx={{ m: 0, mt: 0.5, pl: 2.5, color: 'text.secondary' }}>
          {rider.components.map((component) => (
            <Typography component="li" variant="body2" key={component.key}>
              {component.explanation}
            </Typography>
          ))}
        </Box>
      </Box>
      <Box sx={{ textAlign: 'right' }}>
        <Typography sx={{ fontWeight: 700, fontSize: '1.25rem', lineHeight: 1 }}>
          {rider.score}
        </Typography>
        <Typography variant="caption" color="text.secondary">
          fit score
        </Typography>
      </Box>
    </Box>
  );
}

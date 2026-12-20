import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import FormControlLabel from '@mui/material/FormControlLabel';
import FormLabel from '@mui/material/FormLabel';
import MenuItem from '@mui/material/MenuItem';
import Radio from '@mui/material/Radio';
import RadioGroup from '@mui/material/RadioGroup';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import { useMutation } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { ApiError } from '../api/client';
import { recordAttempt, type AttemptInput, type FailureReason } from '../api/delivery';
import { FAILURE_REASON_LABELS } from '../delivery/labels';

const REASONS = Object.keys(FAILURE_REASON_LABELS) as FailureReason[];

interface RecordAttemptDialogProps {
  open: boolean;
  shipmentId: number;
  onClose: () => void;
  onRecorded: () => void;
}

export function RecordAttemptDialog({
  open,
  shipmentId,
  onClose,
  onRecorded,
}: RecordAttemptDialogProps) {
  const [outcome, setOutcome] = useState<AttemptInput['outcome']>('delivered');
  const [reason, setReason] = useState<FailureReason | ''>('');
  const [notes, setNotes] = useState('');
  const [touched, setTouched] = useState(false);

  const record = useMutation({
    mutationFn: (input: AttemptInput) => recordAttempt(shipmentId, input),
    onSuccess: () => {
      reset();
      onRecorded();
    },
  });

  function reset() {
    setOutcome('delivered');
    setReason('');
    setNotes('');
    setTouched(false);
  }

  const reasonMissing = outcome === 'failed' && reason === '';

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setTouched(true);
    if (reasonMissing) return;
    record.mutate({
      outcome,
      ...(outcome === 'failed' && reason ? { failure_reason: reason } : {}),
      ...(notes.trim() ? { notes: notes.trim() } : {}),
    });
  }

  function handleClose() {
    if (record.isPending) return;
    record.reset();
    reset();
    onClose();
  }

  return (
    <Dialog open={open} onClose={handleClose} fullWidth maxWidth="sm">
      <form noValidate onSubmit={handleSubmit} aria-label="Record delivery attempt">
        <DialogTitle>Record delivery attempt</DialogTitle>
        <DialogContent>
          <Stack spacing={2}>
            {record.isError && (
              <Alert severity="error" role="alert">
                {record.error instanceof ApiError
                  ? record.error.message
                  : 'Could not record the attempt.'}
              </Alert>
            )}
            <div>
              <FormLabel id="attempt-outcome">Outcome</FormLabel>
              <RadioGroup
                row
                aria-labelledby="attempt-outcome"
                value={outcome}
                onChange={(event) => setOutcome(event.target.value as AttemptInput['outcome'])}
              >
                <FormControlLabel value="delivered" control={<Radio />} label="Delivered" />
                <FormControlLabel value="failed" control={<Radio />} label="Failed" />
              </RadioGroup>
            </div>
            {outcome === 'failed' && (
              <TextField
                select
                label="Reason"
                required
                value={reason}
                onChange={(event) => setReason(event.target.value as FailureReason)}
                error={touched && reasonMissing}
                helperText={touched && reasonMissing ? 'Choose why the delivery failed.' : ' '}
              >
                {REASONS.map((value) => (
                  <MenuItem key={value} value={value}>
                    {FAILURE_REASON_LABELS[value]}
                  </MenuItem>
                ))}
              </TextField>
            )}
            <TextField
              label="Notes"
              multiline
              minRows={2}
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              slotProps={{ htmlInput: { maxLength: 500 } }}
              helperText={`${notes.length}/500`}
            />
          </Stack>
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2 }}>
          <Button onClick={handleClose} disabled={record.isPending}>
            Cancel
          </Button>
          <Button type="submit" variant="contained" disabled={record.isPending}>
            {record.isPending ? 'Saving' : 'Save attempt'}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

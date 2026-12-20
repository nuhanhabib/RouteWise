import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Dialog from '@mui/material/Dialog';
import DialogActions from '@mui/material/DialogActions';
import DialogContent from '@mui/material/DialogContent';
import DialogTitle from '@mui/material/DialogTitle';
import MenuItem from '@mui/material/MenuItem';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import { useMutation } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';

import { ApiError } from '../api/client';
import { createMember, type NewMember } from '../api/members';
import { ROLE_LABELS, type Role, type User } from '../auth/types';
import { MIN_PASSWORD_LENGTH, validateMember, type MemberErrors } from '../validation';

const EMPTY: NewMember = { email: '', full_name: '', role: 'viewer', password: '' };

interface AddMemberDialogProps {
  open: boolean;
  onClose: () => void;
  onCreated: (member: User) => void;
}

export function AddMemberDialog({ open, onClose, onCreated }: AddMemberDialogProps) {
  const [form, setForm] = useState<NewMember>(EMPTY);
  const [errors, setErrors] = useState<MemberErrors>({});

  const create = useMutation({
    mutationFn: createMember,
    onSuccess: (member) => {
      setForm(EMPTY);
      setErrors({});
      onCreated(member);
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        const fromServer: MemberErrors = {};
        for (const key of Object.keys(EMPTY) as (keyof NewMember)[]) {
          const message = error.fieldErrors[key]?.[0];
          if (message) fromServer[key] = message;
        }
        setErrors(fromServer);
      }
    },
  });

  function set<K extends keyof NewMember>(key: K, value: NewMember[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = validateMember(form);
    setErrors(found);
    if (Object.keys(found).length === 0) {
      create.mutate({ ...form, email: form.email.trim(), full_name: form.full_name.trim() });
    }
  }

  function handleClose() {
    if (create.isPending) return;
    setForm(EMPTY);
    setErrors({});
    create.reset();
    onClose();
  }

  const hasFieldErrors = Object.keys(errors).length > 0;

  return (
    <Dialog open={open} onClose={handleClose} fullWidth maxWidth="sm">
      <form noValidate onSubmit={handleSubmit} aria-label="Add member">
        <DialogTitle>Add member</DialogTitle>
        <DialogContent>
          <Stack spacing={2.5} sx={{ pt: 1 }}>
            {create.isError && !hasFieldErrors && (
              <Alert severity="error" role="alert">
                {create.error instanceof ApiError
                  ? create.error.message
                  : 'Could not add the member.'}
              </Alert>
            )}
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
              label="Email"
              type="email"
              required
              autoComplete="off"
              value={form.email}
              onChange={(event) => set('email', event.target.value)}
              error={Boolean(errors.email)}
              helperText={errors.email ?? ' '}
            />
            <TextField
              select
              label="Role"
              value={form.role}
              onChange={(event) => set('role', event.target.value as Role)}
              helperText=" "
            >
              {(Object.keys(ROLE_LABELS) as Role[]).map((role) => (
                <MenuItem key={role} value={role}>
                  {ROLE_LABELS[role]}
                </MenuItem>
              ))}
            </TextField>
            <TextField
              label="Temporary password"
              type="password"
              required
              autoComplete="new-password"
              value={form.password}
              onChange={(event) => set('password', event.target.value)}
              error={Boolean(errors.password)}
              helperText={
                errors.password ?? `Share it privately; at least ${MIN_PASSWORD_LENGTH} characters.`
              }
            />
          </Stack>
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2 }}>
          <Button onClick={handleClose} disabled={create.isPending}>
            Cancel
          </Button>
          <Button type="submit" variant="contained" disabled={create.isPending}>
            {create.isPending ? 'Adding' : 'Add member'}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

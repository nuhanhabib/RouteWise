import PersonAddOutlined from '@mui/icons-material/PersonAddOutlined';
import Alert from '@mui/material/Alert';
import Button from '@mui/material/Button';
import Card from '@mui/material/Card';
import MenuItem from '@mui/material/MenuItem';
import Select from '@mui/material/Select';
import Snackbar from '@mui/material/Snackbar';
import Switch from '@mui/material/Switch';
import Table from '@mui/material/Table';
import TableBody from '@mui/material/TableBody';
import TableCell from '@mui/material/TableCell';
import TableContainer from '@mui/material/TableContainer';
import TableHead from '@mui/material/TableHead';
import TablePagination from '@mui/material/TablePagination';
import TableRow from '@mui/material/TableRow';
import Typography from '@mui/material/Typography';
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { ApiError } from '../api/client';
import { listMembers, updateMember, type MemberChanges } from '../api/members';
import { useAuth } from '../auth/AuthContext';
import { ROLE_LABELS, type Role, type User } from '../auth/types';
import { EmptyState } from '../components/EmptyState';
import { ErrorState } from '../components/ErrorState';
import { LoadingState } from '../components/LoadingState';
import { PageHeader } from '../components/PageHeader';
import { AddMemberDialog } from './AddMemberDialog';

const PAGE_SIZE = 25;
const ROLES = Object.keys(ROLE_LABELS) as Role[];
// On narrow screens the email moves under the name so role and status stay visible.
const HIDE_ON_PHONE = { display: { xs: 'none', sm: 'table-cell' } };

export function TeamPage() {
  const { user: currentUser } = useAuth();
  const queryClient = useQueryClient();
  const [page, setPage] = useState(0);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [notice, setNotice] = useState<{ severity: 'success' | 'error'; text: string } | null>(
    null,
  );

  const members = useQuery({
    queryKey: ['members', page],
    queryFn: ({ signal }) => listMembers(page + 1, signal),
    placeholderData: keepPreviousData,
  });

  const update = useMutation({
    mutationFn: ({ id, changes }: { id: number; changes: MemberChanges }) =>
      updateMember(id, changes),
    onSuccess: (member) => {
      setNotice({ severity: 'success', text: `Updated ${member.full_name}.` });
      void queryClient.invalidateQueries({ queryKey: ['members'] });
    },
    onError: (error) => {
      const text = error instanceof ApiError ? error.message : 'Could not update the member.';
      setNotice({ severity: 'error', text });
    },
  });

  function renderBody() {
    if (members.isPending) return <LoadingState label="Loading team" />;
    if (members.isError) {
      return (
        <ErrorState message="Could not load the team." onRetry={() => void members.refetch()} />
      );
    }
    if (members.data.results.length === 0) {
      return <EmptyState title="No members yet" description="Add the first member of your team." />;
    }
    return (
      <>
        <TableContainer>
          <Table aria-label="Team members">
            <TableHead>
              <TableRow>
                <TableCell>Name</TableCell>
                <TableCell sx={HIDE_ON_PHONE}>Email</TableCell>
                <TableCell sx={{ width: { xs: 130, sm: 180 } }}>Role</TableCell>
                <TableCell sx={{ width: 110 }}>Active</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {members.data.results.map((member) => (
                <MemberRow
                  key={member.id}
                  member={member}
                  isSelf={member.id === currentUser?.id}
                  disabled={update.isPending}
                  onChange={(changes) => update.mutate({ id: member.id, changes })}
                />
              ))}
            </TableBody>
          </Table>
        </TableContainer>
        <TablePagination
          component="div"
          count={members.data.count}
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
        title="Team"
        description="Manage who can access your organization and what they can do."
        actions={
          <Button
            variant="contained"
            startIcon={<PersonAddOutlined />}
            onClick={() => setDialogOpen(true)}
          >
            Add member
          </Button>
        }
      />
      <Card>{renderBody()}</Card>

      <AddMemberDialog
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        onCreated={(member) => {
          setDialogOpen(false);
          setNotice({ severity: 'success', text: `Added ${member.full_name}.` });
          void queryClient.invalidateQueries({ queryKey: ['members'] });
        }}
      />

      <Snackbar
        open={notice !== null}
        autoHideDuration={5000}
        onClose={() => setNotice(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      >
        {notice ? (
          <Alert severity={notice.severity} onClose={() => setNotice(null)} variant="filled">
            {notice.text}
          </Alert>
        ) : undefined}
      </Snackbar>
    </>
  );
}

interface MemberRowProps {
  member: User;
  isSelf: boolean;
  disabled: boolean;
  onChange: (changes: MemberChanges) => void;
}

function MemberRow({ member, isSelf, disabled, onChange }: MemberRowProps) {
  const roleLabelId = `role-${member.id}`;
  return (
    <TableRow hover>
      <TableCell>
        <Typography variant="body2" sx={{ fontWeight: 600 }}>
          {member.full_name}
          {isSelf && (
            <Typography component="span" variant="body2" color="text.secondary">
              {' '}
              (you)
            </Typography>
          )}
        </Typography>
        <Typography
          variant="caption"
          color="text.secondary"
          sx={{ display: { xs: 'block', sm: 'none' }, wordBreak: 'break-all' }}
        >
          {member.email}
        </Typography>
      </TableCell>
      <TableCell sx={HIDE_ON_PHONE}>{member.email}</TableCell>
      <TableCell>
        <Select
          size="small"
          fullWidth
          value={member.role}
          disabled={disabled}
          inputProps={{ 'aria-label': `Role for ${member.full_name}`, id: roleLabelId }}
          onChange={(event) => onChange({ role: event.target.value as Role })}
        >
          {ROLES.map((role) => (
            <MenuItem key={role} value={role}>
              {ROLE_LABELS[role]}
            </MenuItem>
          ))}
        </Select>
      </TableCell>
      <TableCell>
        <Switch
          checked={member.is_active}
          disabled={disabled || isSelf}
          onChange={(event) => onChange({ is_active: event.target.checked })}
          slotProps={{ input: { 'aria-label': `${member.full_name} is active` } }}
        />
      </TableCell>
    </TableRow>
  );
}

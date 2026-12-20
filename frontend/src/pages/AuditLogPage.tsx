import Card from '@mui/material/Card';
import Table from '@mui/material/Table';
import TableBody from '@mui/material/TableBody';
import TableCell from '@mui/material/TableCell';
import TableContainer from '@mui/material/TableContainer';
import TableHead from '@mui/material/TableHead';
import TablePagination from '@mui/material/TablePagination';
import TableRow from '@mui/material/TableRow';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useState } from 'react';

import { listAuditLog } from '../api/members';
import { EmptyState } from '../components/EmptyState';
import { ErrorState } from '../components/ErrorState';
import { LoadingState } from '../components/LoadingState';
import { PageHeader } from '../components/PageHeader';
import { describeChanges } from '../format';

const PAGE_SIZE = 25;
const dateFormat = new Intl.DateTimeFormat('en-GB', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'Asia/Dhaka',
});

export function AuditLogPage() {
  const [page, setPage] = useState(0);
  const log = useQuery({
    queryKey: ['audit-log', page],
    queryFn: ({ signal }) => listAuditLog(page + 1, signal),
    placeholderData: keepPreviousData,
  });

  function renderBody() {
    if (log.isPending) return <LoadingState label="Loading audit log" />;
    if (log.isError) {
      return (
        <ErrorState message="Could not load the audit log." onRetry={() => void log.refetch()} />
      );
    }
    if (log.data.results.length === 0) {
      return <EmptyState title="No activity yet" />;
    }
    return (
      <>
        <TableContainer>
          <Table aria-label="Audit log">
            <TableHead>
              <TableRow>
                <TableCell>When</TableCell>
                <TableCell>Action</TableCell>
                <TableCell>By</TableCell>
                <TableCell>Target</TableCell>
                <TableCell>Details</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {log.data.results.map((entry) => (
                <TableRow key={entry.id} hover>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>
                    {dateFormat.format(new Date(entry.created_at))}
                  </TableCell>
                  <TableCell>{entry.action_label}</TableCell>
                  <TableCell>{entry.actor_email || 'System'}</TableCell>
                  <TableCell>{entry.target_label}</TableCell>
                  <TableCell>{describeChanges(entry.changes)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
        <TablePagination
          component="div"
          count={log.data.count}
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
        title="Audit log"
        description="A permanent record of sign-ins, member changes and role changes."
      />
      <Card>{renderBody()}</Card>
    </>
  );
}

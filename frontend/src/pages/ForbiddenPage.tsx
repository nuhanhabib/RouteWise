import Button from '@mui/material/Button';
import { Link } from 'react-router';

import { EmptyState } from '../components/EmptyState';

export function ForbiddenPage() {
  return (
    <EmptyState
      title="You do not have access to this page"
      description="Ask an admin in your organization if you need this permission."
      action={
        <Button component={Link} to="/" variant="outlined">
          Back to overview
        </Button>
      }
    />
  );
}

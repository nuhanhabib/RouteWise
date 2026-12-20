import Button from '@mui/material/Button';
import { Link } from 'react-router';

import { EmptyState } from '../components/EmptyState';

export function NotFoundPage() {
  return (
    <EmptyState
      title="Page not found"
      description="The page you are looking for does not exist or has moved."
      action={
        <Button component={Link} to="/" variant="outlined">
          Back to overview
        </Button>
      }
    />
  );
}

import Card from '@mui/material/Card';
import CardContent from '@mui/material/CardContent';
import Grid from '@mui/material/Grid';
import Typography from '@mui/material/Typography';

import { useAuth } from '../auth/AuthContext';
import { ROLE_LABELS, type Role } from '../auth/types';
import { PageHeader } from '../components/PageHeader';

const ROLE_CAPABILITIES: Record<Role, string[]> = {
  admin: [
    'Manage team members and their roles',
    'Review the audit log',
    'Everything a dispatcher can do',
  ],
  dispatcher: [
    'Create shipments and assign riders',
    'Record delivery attempts',
    'Add and edit riders',
  ],
  viewer: ['View shipments, riders and their delivery history', 'View analytics and export CSV'],
};

export function OverviewPage() {
  const { user } = useAuth();
  if (!user) return null;

  return (
    <>
      <PageHeader
        title="Overview"
        description={`Signed in to ${user.organization.name} as ${ROLE_LABELS[user.role].toLowerCase()}.`}
      />
      <Grid container spacing={3}>
        <Grid size={{ xs: 12, md: 6 }}>
          <Card>
            <CardContent>
              <Typography variant="h2" gutterBottom>
                Your access
              </Typography>
              <Typography component="ul" sx={{ pl: 2.5, m: 0, color: 'text.secondary' }}>
                {ROLE_CAPABILITIES[user.role].map((capability) => (
                  <li key={capability}>{capability}</li>
                ))}
              </Typography>
            </CardContent>
          </Card>
        </Grid>
        <Grid size={{ xs: 12, md: 6 }}>
          <Card>
            <CardContent>
              <Typography variant="h2" gutterBottom>
                Organization
              </Typography>
              <Typography color="text.secondary">{user.organization.name}</Typography>
              <Typography variant="body2" color="text.secondary">
                Identifier: {user.organization.slug}
              </Typography>
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </>
  );
}

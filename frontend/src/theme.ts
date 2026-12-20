import { createTheme } from '@mui/material/styles';

// System fonts keep the page fast and avoid loading third-party assets, which the
// Content-Security-Policy would block anyway.
const fontFamily = [
  'system-ui',
  '-apple-system',
  '"Segoe UI"',
  'Roboto',
  '"Helvetica Neue"',
  'Arial',
  'sans-serif',
].join(',');

export const theme = createTheme({
  palette: {
    mode: 'light',
    primary: { main: '#0f4c5c', contrastText: '#ffffff' },
    secondary: { main: '#5f6b7a' },
    background: { default: '#f5f7f9', paper: '#ffffff' },
    divider: '#e3e8ee',
    text: { primary: '#1a2733', secondary: '#5b6b7b' },
  },
  shape: { borderRadius: 8 },
  typography: {
    fontFamily,
    h1: { fontSize: '1.75rem', fontWeight: 600 },
    h2: { fontSize: '1.375rem', fontWeight: 600 },
    h3: { fontSize: '1.125rem', fontWeight: 600 },
    button: { textTransform: 'none', fontWeight: 600 },
  },
  components: {
    MuiButton: { defaultProps: { disableElevation: true } },
    MuiPaper: { defaultProps: { elevation: 0 } },
    MuiCard: { styleOverrides: { root: { border: '1px solid #e3e8ee' } } },
    MuiTableCell: { styleOverrides: { head: { fontWeight: 600, color: '#5b6b7b' } } },
    MuiTextField: { defaultProps: { fullWidth: true } },
  },
});

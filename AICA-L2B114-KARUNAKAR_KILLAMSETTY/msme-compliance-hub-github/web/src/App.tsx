import { lazy, Suspense, type ReactNode } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { useAuth } from './context/AuthContext';
import { HelpProvider } from './context/HelpContext';
import { Layout } from './components/Layout';
import { ErrorBox, Spinner } from './components/ui';
import LoginPage from './pages/LoginPage';
import InactivePage from './pages/InactivePage';
import ChangePasswordPage from './pages/ChangePasswordPage';
import { PageHeader } from './components/ui';
import type { Perm } from './lib/roles';

const Dashboard = lazy(() => import('./pages/DashboardPage'));
const Actions = lazy(() => import('./pages/ActionQueuePage'));
const Vendors = lazy(() => import('./pages/VendorsPage'));
const VendorDetail = lazy(() => import('./pages/VendorDetailPage'));
const Invoices = lazy(() => import('./pages/InvoicesPage'));
const InvoiceDetail = lazy(() => import('./pages/InvoiceDetailPage'));
const Interest = lazy(() => import('./pages/InterestPage'));
const RunDetail = lazy(() => import('./pages/InterestRunPage'));
const Rates = lazy(() => import('./pages/RatesPage'));
const Reports = lazy(() => import('./pages/ReportsPage'));
const Calendar = lazy(() => import('./pages/CalendarPage'));
const Uploads = lazy(() => import('./pages/UploadsPage'));
const Help = lazy(() => import('./pages/HelpPage'));
const Admin = lazy(() => import('./pages/AdminPage'));

function Gate({ perm, children }: { perm: Perm; children: ReactNode }) {
  const { can } = useAuth();
  if (!can(perm)) return <div className="p-6 text-sm text-slate-500">You do not have access to this screen.</div>;
  return <>{children}</>;
}

export default function App() {
  const { loading, session, me, meError, signOut } = useAuth();
  if (loading) return <Spinner label="Signing in…" />;
  if (!session) return <LoginPage />;
  if (meError)
    return (
      <div className="mx-auto max-w-lg p-6">
        <ErrorBox error={meError} />
        <button className="mt-2 text-sm underline" onClick={() => void signOut()}>
          Sign out
        </button>
      </div>
    );
  if (!me || !me.active) return <InactivePage />;
  if (me.must_change_password) return <ChangePasswordPage forced />;

  return (
    <HelpProvider>
      <Suspense fallback={<Spinner />}>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Dashboard />} />
            <Route path="actions" element={<Actions />} />
            <Route path="action-queue" element={<Actions />} />
            <Route path="vendors" element={<Vendors />} />
            <Route path="vendors/:udyam" element={<VendorDetail />} />
            <Route path="invoices" element={<Invoices />} />
            <Route path="invoices/:id" element={<InvoiceDetail />} />
            <Route path="interest" element={<Interest />} />
            <Route path="interest/runs/:id" element={<RunDetail />} />
            <Route path="rates" element={<Rates />} />
            <Route path="reports" element={<Reports />} />
            <Route path="calendar" element={<Calendar />} />
            <Route path="uploads" element={<Uploads />} />
            <Route path="help" element={<Help />} />
            <Route path="help/:id" element={<Help />} />
            <Route path="account" element={<div><PageHeader title="Change password" sub={me.email} /><ChangePasswordPage /></div>} />
            <Route path="admin" element={<Gate perm="admin"><Admin /></Gate>} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </Suspense>
    </HelpProvider>
  );
}

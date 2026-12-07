import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "@/lib/auth";
import { Layout } from "@/components/Layout";
import { ToastHost } from "@/components/ui";
import { LoginPage } from "@/pages/Login";
import { NewInvoicePage } from "@/pages/NewInvoice";
import { AdvancePage } from "@/pages/Advance";
import { PendingPage } from "@/pages/Pending";
import { MenuPage } from "@/pages/MenuPage";
import { GuestDetailsPage } from "@/pages/GuestDetails";
import { KotPage } from "@/pages/KotPage";
import { SettingsPage } from "@/pages/Settings";
import { PublicBillPage } from "@/pages/PublicBill";
import { TempSharePage } from "@/pages/TempShare";
import type { ReactNode } from "react";

const qc = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: true, staleTime: 5_000 } },
});

function Protected({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-full grid place-items-center text-sm" style={{ background: "#0c2c2a", color: "rgba(255,255,255,0.8)" }}>
        Loading Samlaun…
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function InvoiceGate({ children }: { children: ReactNode }) {
  const { canInvoice, homePath } = useAuth();
  if (!canInvoice) return <Navigate to={homePath} replace />;
  return <>{children}</>;
}

function KotGate({ children }: { children: ReactNode }) {
  const { canKot, homePath } = useAuth();
  if (!canKot) return <Navigate to={homePath} replace />;
  return <>{children}</>;
}

function MenuGate({ children }: { children: ReactNode }) {
  const { canMenu, homePath } = useAuth();
  if (!canMenu) return <Navigate to={homePath} replace />;
  return <>{children}</>;
}

function GuestsGate({ children }: { children: ReactNode }) {
  const { canGuests, homePath } = useAuth();
  if (!canGuests) return <Navigate to={homePath} replace />;
  return <>{children}</>;
}

function AdminGate({ children }: { children: ReactNode }) {
  const { isAdmin, homePath } = useAuth();
  if (!isAdmin) return <Navigate to={homePath} replace />;
  return <>{children}</>;
}

function HomeGate() {
  const { homePath, canInvoice, canKot, logout } = useAuth();
  if (canKot || canInvoice) return <Navigate to={homePath} replace />;
  return (
    <div className="busy-app min-h-full grid place-items-center p-4">
      <div className="busy-win w-full max-w-sm">
        <div className="busy-win-title">
          <span>Access</span>
        </div>
        <div className="busy-win-body space-y-3 text-sm">
          <p>This user has no billing screens assigned. Ask Owner to set Role to admin, staff, or kot.</p>
          <button type="button" className="menu-item border border-[var(--line)]" onClick={logout}>
            Back to login
          </button>
        </div>
      </div>
    </div>
  );
}

function FallbackHome() {
  const { homePath } = useAuth();
  return <Navigate to={homePath} replace />;
}

export default function App() {
  return (
    <QueryClientProvider client={qc}>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/i/*" element={<PublicBillPage />} />
            <Route path="/s/:token" element={<TempSharePage />} />
            <Route
              element={
                <Protected>
                  <Layout />
                </Protected>
              }
            >
              <Route index element={<HomeGate />} />
              <Route
                path="kot"
                element={
                  <KotGate>
                    <KotPage />
                  </KotGate>
                }
              />
              <Route
                path="invoice"
                element={
                  <InvoiceGate>
                    <NewInvoicePage />
                  </InvoiceGate>
                }
              />
              <Route
                path="advance"
                element={
                  <InvoiceGate>
                    <AdvancePage />
                  </InvoiceGate>
                }
              />
              <Route
                path="pending"
                element={
                  <InvoiceGate>
                    <PendingPage />
                  </InvoiceGate>
                }
              />
              <Route
                path="menu"
                element={
                  <MenuGate>
                    <MenuPage />
                  </MenuGate>
                }
              />
              <Route
                path="guests"
                element={
                  <GuestsGate>
                    <GuestDetailsPage />
                  </GuestsGate>
                }
              />
              <Route
                path="settings"
                element={
                  <AdminGate>
                    <SettingsPage />
                  </AdminGate>
                }
              />
            </Route>
            <Route path="*" element={<FallbackHome />} />
          </Routes>
          <ToastHost />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

import "./index.css"

import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { StrictMode, type ReactNode } from "react"
import { createRoot } from "react-dom/client"
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom"

import { AppShell } from "@/components/AppShell"
import { LogoMark } from "@/components/Logo"
import { Toaster } from "@/components/ui/sonner"
import { TooltipProvider } from "@/components/ui/tooltip"
import { ApiError } from "@/lib/api"
import { hasRole, SessionProvider, useSession } from "@/lib/session"
import { ColorModeProvider } from "@/lib/theme"
import {
  AiPage, AuditPage, BranchesPage, HistoryPage, OrganizationPage, OutboxPage, RetentionPage, RulesPage, TypesPage, UsersPage,
} from "@/pages/admin"
import { ChangePasswordPage, LoginPage, SetupPage } from "@/pages/auth"
import { DashboardPage } from "@/pages/Dashboard"
import { MyReportsPage } from "@/pages/MyReports"
import { ReportDetailPage } from "@/pages/ReportDetail"
import { ApprovalsPage, ApQueuePage, ExportsPage, InsightsPage } from "@/pages/review"

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: (n, e) => !(e instanceof ApiError && [401, 403, 404].includes(e.status)) && n < 2,
      refetchOnWindowFocus: true,
    },
  },
})

function Splash() {
  return (
    <div className="grid min-h-screen place-items-center">
      <LogoMark className="size-14 animate-pulse" animated />
    </div>
  )
}

function Guard({ children, role }: { children: ReactNode; role?: string | string[] }) {
  const { session } = useSession()
  const loc = useLocation()
  if (session.setup_required) return <Navigate to="/setup" replace />
  if (!session.user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />
  if (session.user.must_change_password) return <Navigate to="/change-password" replace />
  const roles = role ? (Array.isArray(role) ? role : [role]) : []
  if (roles.length && !roles.some(r => hasRole(session, r))) return <Navigate to="/" replace />
  return <AppShell>{children}</AppShell>
}

function Public({ children }: { children: ReactNode }) {
  const { session } = useSession()
  if (session.setup_required) return <Navigate to="/setup" replace />
  if (session.user && !session.user.must_change_password) return <Navigate to="/" replace />
  return <>{children}</>
}

function SetupRoute() {
  const { session } = useSession()
  return session.setup_required ? <SetupPage /> : <Navigate to="/" replace />
}

function PasswordRoute() {
  const { session } = useSession()
  if (!session.user) return <Navigate to="/login" replace />
  return session.user.must_change_password ? <ChangePasswordPage /> : <AppShell><ChangePasswordPage /></AppShell>
}

function App() {
  return (
    <Routes>
      <Route path="/setup" element={<SetupRoute />} />
      <Route path="/login" element={<Public><LoginPage /></Public>} />
      <Route path="/change-password" element={<PasswordRoute />} />
      <Route path="/" element={<Guard><MyReportsPage /></Guard>} />
      <Route path="/reports/:id" element={<Guard><ReportDetailPage /></Guard>} />
      <Route path="/approvals" element={<Guard><ApprovalsPage /></Guard>} />
      <Route path="/ap" element={<Guard role="ap"><ApQueuePage /></Guard>} />
      <Route path="/ap/exports" element={<Guard role="ap"><ExportsPage /></Guard>} />
      <Route path="/insights" element={<Guard role={["ap", "admin"]}><InsightsPage /></Guard>} />
      <Route path="/dashboard" element={<Guard role={["ap", "admin"]}><DashboardPage /></Guard>} />
      <Route path="/admin/organization" element={<Guard role="admin"><OrganizationPage /></Guard>} />
      <Route path="/admin/users" element={<Guard role="admin"><UsersPage /></Guard>} />
      <Route path="/admin/branches" element={<Guard role="admin"><BranchesPage /></Guard>} />
      <Route path="/admin/types" element={<Guard role="admin"><TypesPage /></Guard>} />
      <Route path="/admin/rules" element={<Guard role="admin"><RulesPage /></Guard>} />
      <Route path="/admin/history" element={<Guard role="admin"><HistoryPage /></Guard>} />
      <Route path="/admin/ai" element={<Guard role="admin"><AiPage /></Guard>} />
      <Route path="/admin/outbox" element={<Guard role="admin"><OutboxPage /></Guard>} />
      <Route path="/admin/audit" element={<Guard role="admin"><AuditPage /></Guard>} />
      <Route path="/admin/retention" element={<Guard role="admin"><RetentionPage /></Guard>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ColorModeProvider>
        <TooltipProvider delayDuration={200}>
          <BrowserRouter>
            <SessionProvider fallback={<Splash />}>
              <App />
            </SessionProvider>
          </BrowserRouter>
          <Toaster richColors position="top-right" />
        </TooltipProvider>
      </ColorModeProvider>
    </QueryClientProvider>
  </StrictMode>,
)

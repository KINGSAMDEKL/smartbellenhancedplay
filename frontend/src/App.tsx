import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Suspense, lazy, type ReactNode } from "react";
import { useAuth, isAdminLike } from "@/providers/auth";
import { LoadingScreen } from "@/components/ui/misc";
import { AppShell } from "@/components/layout/AppShell";
import { NotificationsListener } from "@/components/NotificationsListener";

// Route-level code-splitting: each page is a separate lazy chunk so the initial
// bundle stays small and heavy pages (Admin, Chat) load on demand.
const LoginPage = lazy(() => import("@/pages/LoginPage"));
const ChatPage = lazy(() => import("@/pages/ChatPage"));
const SettingsPage = lazy(() => import("@/pages/SettingsPage"));
const AdminPage = lazy(() => import("@/pages/AdminPage"));
const DisplayPage = lazy(() => import("@/pages/DisplayPage"));
const BellMonitorPage = lazy(() => import("@/pages/BellMonitorPage"));
const NotFoundPage = lazy(() => import("@/pages/NotFoundPage"));

function RequireAuth({ children, adminOnly }: { children: ReactNode; adminOnly?: boolean }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <LoadingScreen />;
  if (!user) return <Navigate to="/login" state={{ from: location }} replace />;
  if (adminOnly && !isAdminLike(user)) return <Navigate to="/" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <>
      <NotificationsListener />
      <Suspense fallback={<LoadingScreen />}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />

        {/* Public kiosk screens (no auth) */}
        <Route path="/display/:className" element={<DisplayPage />} />

        {/* Authenticated app shell */}
        <Route
          element={
            <RequireAuth>
              <AppShell />
            </RequireAuth>
          }
        >
          <Route path="/" element={<ChatPage />} />
          <Route path="/chat/:conversationId" element={<ChatPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route
            path="/bell-monitor"
            element={
              <RequireAuth adminOnly>
                <BellMonitorPage />
              </RequireAuth>
            }
          />
          <Route
            path="/admin"
            element={
              <RequireAuth adminOnly>
                <AdminPage />
              </RequireAuth>
            }
          />
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Routes>
      </Suspense>
    </>
  );
}

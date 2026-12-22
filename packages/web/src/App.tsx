import {
  BrowserRouter as Router,
  Navigate,
  Routes,
  Route,
} from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";

import { ThemeProvider } from "@/components/theme-provider";
import { AuthProvider } from "@/components/auth-provider";
import { RequireAuth } from "@/components/require-auth";
import { Layout } from "@/components/layout/layout";
import { Dashboard } from "@/pages/dashboard";
import { DeviceDetail } from "@/pages/device-detail";
import { Provisioning } from "@/pages/provisioning";
import { BackupSchedules } from "@/pages/backup-schedules";
import { Settings } from "@/pages/settings";
import { Login } from "@/pages/login";
import { queryClient } from "@/lib/query-client";

import "@/i18n";

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider defaultTheme="system" storageKey="shelly-manager-theme">
        <Router>
          <AuthProvider>
            <Routes>
              <Route path="/login" element={<Login />} />
              <Route
                path="/"
                element={
                  <RequireAuth>
                    <Layout />
                  </RequireAuth>
                }
              >
                <Route index element={<Dashboard />} />
                <Route path="devices/:ip" element={<DeviceDetail />} />
                <Route path="provisioning" element={<Provisioning />} />
                <Route path="backups" element={<BackupSchedules />} />
                <Route path="settings" element={<Settings />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Route>
            </Routes>
          </AuthProvider>
        </Router>
      </ThemeProvider>
    </QueryClientProvider>
  );
}

export default App;

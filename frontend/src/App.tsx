import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { LoadingState, OfflineState } from "./components/StateViews";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { AlertsPage } from "./pages/AlertsPage";
import { BusRegistryPage } from "./pages/BusRegistryPage";
import { CamerasPage } from "./pages/CamerasPage";
import { EventLogsPage } from "./pages/EventLogsPage";
import { LiveMonitorPage } from "./pages/LiveMonitorPage";
import { LoginPage } from "./pages/LoginPage";
import { OverviewPage } from "./pages/OverviewPage";
import { SettingsPage } from "./pages/SettingsPage";

const AppRoutes: React.FC = () => {
  const { user, loading, offline, refreshUser } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center p-6 bg-slate-50 dark:bg-slate-950">
        <div className="max-w-md w-full">
          <LoadingState label="Initializing Smart Campus Bus Monitor..." />
        </div>
      </div>
    );
  }

  if (offline && !user) {
    return (
      <div className="min-h-screen flex items-center justify-center p-6 bg-slate-50 dark:bg-slate-950">
        <div className="max-w-md w-full">
          <OfflineState onRetry={() => void refreshUser()} />
        </div>
      </div>
    );
  }

  if (!user) {
    return <LoginPage />;
  }

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<OverviewPage />} />
        <Route path="live" element={<LiveMonitorPage />} />
        <Route path="buses" element={<BusRegistryPage />} />
        <Route path="events" element={<EventLogsPage />} />
        <Route path="cameras" element={<CamerasPage />} />
        <Route path="alerts" element={<AlertsPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
};

export function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;

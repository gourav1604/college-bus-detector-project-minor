import React, { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  BellRing,
  Bus as BusIcon,
  Camera as CameraIcon,
  ClipboardList,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Radio,
  Settings as SettingsIcon,
  ShieldCheck,
  Sun,
  X,
} from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/live", label: "Live Monitor", icon: Radio, end: false },
  { to: "/buses", label: "Bus Registry", icon: BusIcon, end: false },
  { to: "/events", label: "Event Logs", icon: ClipboardList, end: false },
  { to: "/cameras", label: "Cameras", icon: CameraIcon, end: false },
  { to: "/alerts", label: "Alerts", icon: BellRing, end: false },
  { to: "/settings", label: "Settings", icon: SettingsIcon, end: false },
];

export const Layout: React.FC = () => {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [nowStr, setNowStr] = useState(() => new Date().toLocaleTimeString());
  const [campusName, setCampusName] = useState("SISTEC-R Smart Campus");
  const [apiOnline, setApiOnline] = useState<boolean>(true);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setNowStr(new Date().toLocaleTimeString());
    }, 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    let mounted = true;
    const pollHealth = async () => {
      try {
        const res = await apiRequest<{ status: string; campus_name?: string }>("/api/health");
        if (mounted) {
          setApiOnline(res.status === "ok");
          if (res.campus_name) setCampusName(res.campus_name);
        }
      } catch {
        if (mounted) setApiOnline(false);
      }
    };
    void pollHealth();
    const id = window.setInterval(() => void pollHealth(), 15000);
    return () => {
      mounted = false;
      window.clearInterval(id);
    };
  }, []);

  const SidebarContent = () => (
    <div className="flex flex-col h-full bg-slate-900 text-slate-100 w-64 border-r border-slate-800">
      <div className="px-5 py-5 border-b border-slate-800 flex items-center gap-3">
        <div className="w-9 h-9 rounded-xl bg-teal-600/20 border border-teal-500/40 flex items-center justify-center text-teal-400">
          <ShieldCheck className="w-5 h-5" />
        </div>
        <div className="min-w-0">
          <p className="text-xs uppercase tracking-widest text-teal-400 font-bold">Smart Campus</p>
          <p className="text-sm font-bold text-white truncate">Bus Gate Monitor</p>
        </div>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto" aria-label="Primary Navigation">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={() => setSidebarOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium transition ${
                isActive
                  ? "bg-teal-600 text-white shadow-sm"
                  : "text-slate-300 hover:bg-slate-800 hover:text-white"
              }`
            }
          >
            <Icon className="w-4 h-4 shrink-0" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="p-4 border-t border-slate-800 text-[11px] text-slate-400 space-y-1">
        <p className="font-semibold text-slate-300">Team HACKSTROM · SISTEC-R</p>
        <p>YOLO11 + ByteTrack + Plate OCR</p>
        <p className="text-slate-500">Privacy: No face recognition</p>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block shrink-0">
        <div className="sticky top-0 h-screen">
          <SidebarContent />
        </div>
      </aside>

      {/* Mobile Sidebar Drawer */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-slate-950/60" onClick={() => setSidebarOpen(false)} />
          <div className="relative z-10 h-full">
            <SidebarContent />
            <button
              type="button"
              aria-label="Close navigation"
              onClick={() => setSidebarOpen(false)}
              className="absolute top-4 right-3 p-1.5 rounded-lg bg-slate-800 text-slate-200"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* Main Column */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 h-16 bg-white/95 dark:bg-slate-900/95 backdrop-blur border-b border-slate-200 dark:border-slate-800 px-4 lg:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              aria-label="Open navigation menu"
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-2 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="min-w-0">
              <h1 className="text-sm sm:text-base font-bold text-slate-900 dark:text-white truncate">
                {campusName}
              </h1>
              <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                <span
                  className={`inline-block w-2 h-2 rounded-full ${
                    apiOnline ? "bg-emerald-500" : "bg-rose-500"
                  }`}
                />
                <span>{apiOnline ? "System Online" : "API Unreachable"}</span>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-100 dark:bg-slate-800 text-xs font-mono tabular-nums text-slate-700 dark:text-slate-300">
              {nowStr}
            </div>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle light or dark theme"
              className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              {theme === "dark" ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            </button>

            {user && (
              <div className="flex items-center gap-2.5 pl-2 border-l border-slate-200 dark:border-slate-800">
                <div className="hidden md:block text-right">
                  <p className="text-xs font-semibold text-slate-900 dark:text-slate-100 leading-tight">
                    {user.full_name}
                  </p>
                  <p className="text-[11px] uppercase tracking-wider font-semibold text-teal-600 dark:text-teal-400">
                    {user.role}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={logout}
                  title="Sign Out"
                  className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">Sign Out</span>
                </button>
              </div>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-7xl w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
};

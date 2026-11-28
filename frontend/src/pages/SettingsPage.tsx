import React, { useCallback, useEffect, useState } from "react";
import { Cpu, Database, HardDrive, Save, Shield, Trash2, UserPlus } from "lucide-react";
import { ApiError, apiRequest } from "../api/client";
import type { SystemSettings, User } from "../api/types";
import { ErrorState, LoadingState, OfflineState, PermissionDeniedState } from "../components/StateViews";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";

export const SettingsPage: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";

  const [cfg, setCfg] = useState<SystemSettings | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [offline, setOffline] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // User creation form
  const [newUsername, setNewUsername] = useState("");
  const [newFullName, setNewFullName] = useState("");
  const [newRole, setNewRole] = useState<"operator" | "admin">("operator");
  const [newPassword, setNewPassword] = useState("");

  const loadSettings = useCallback(async () => {
    setError(null);
    try {
      const s = await apiRequest<SystemSettings>("/api/settings");
      setCfg(s);
      if (isAdmin) {
        const uList = await apiRequest<User[]>("/api/auth/users");
        setUsers(uList);
      }
      setOffline(false);
    } catch (err) {
      if (err instanceof ApiError && err.isOffline) {
        setOffline(true);
      } else {
        setError(err instanceof Error ? err.message : "Failed to load settings.");
      }
    } finally {
      setLoading(false);
    }
  }, [isAdmin]);

  useEffect(() => {
    void loadSettings();
  }, [loadSettings]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cfg || !isAdmin) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await apiRequest<SystemSettings>("/api/settings", {
        method: "PATCH",
        body: JSON.stringify({
          campus_name: cfg.campus_name,
          detection_conf_threshold: cfg.detection_conf_threshold,
          ocr_min_confidence: cfg.ocr_min_confidence,
          duplicate_event_cooldown_sec: cfg.duplicate_event_cooldown_sec,
          line_hysteresis_margin: cfg.line_hysteresis_margin,
          evidence_retention_days: cfg.evidence_retention_days,
          repeated_movement_window_min: cfg.repeated_movement_window_min,
          missed_exit_threshold_hours: cfg.missed_exit_threshold_hours,
          operating_hour_start: cfg.operating_hour_start,
          operating_hour_end: cfg.operating_hour_end,
        }),
      });
      setCfg(updated);
      setNotice("System configuration saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save settings.");
    } finally {
      setSaving(false);
    }
  };

  const handleCleanupEvidence = async () => {
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<{ deleted_files: number; cleared_event_refs: number }>(
        "/api/settings/cleanup-evidence",
        { method: "POST" }
      );
      setNotice(
        `Evidence cleanup complete: removed ${res.deleted_files} expired files and cleared ${res.cleared_event_refs} references.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evidence cleanup failed.");
    }
  };

  const handleDemoAction = async (mode: "seed-demo" | "clear-demo") => {
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<Record<string, number>>(`/api/settings/${mode}`, { method: "POST" });
      setNotice(
        mode === "seed-demo"
          ? `Demo seed loaded (${res.demo_events_created ?? 0} sample events added).`
          : `Cleared ${res.demo_events_removed ?? 0} demo seed events.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo action failed.");
    }
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const created = await apiRequest<User>("/api/auth/users", {
        method: "POST",
        body: JSON.stringify({
          username: newUsername,
          full_name: newFullName,
          role: newRole,
          password: newPassword,
        }),
      });
      setUsers((prev) => [...prev, created]);
      setNewUsername("");
      setNewFullName("");
      setNewPassword("");
      setNotice(`Created ${created.role} account '${created.username}'.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create user.");
    }
  };

  if (loading) return <LoadingState label="Loading settings & diagnostics..." />;
  if (offline) return <OfflineState onRetry={() => void loadSettings()} />;
  if (!cfg) return error ? <ErrorState message={error} onRetry={() => void loadSettings()} /> : null;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-900 dark:text-white">System Settings &amp; Diagnostics</h2>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Pipeline thresholds, evidence retention, hardware readiness, and access control
        </p>
      </div>

      {!isAdmin && (
        <PermissionDeniedState message="Signed in as Security Operator (read-only settings). Only Administrators can edit thresholds, run cleanup, or manage user accounts." />
      )}

      {error && <ErrorState message={error} onRetry={() => void loadSettings()} />}
      {notice && (
        <div className="p-3.5 rounded-xl bg-teal-50 dark:bg-teal-950/30 border border-teal-200 dark:border-teal-800 text-xs text-teal-900 dark:text-teal-200">
          {notice}
        </div>
      )}

      {/* Hardware & Model Diagnostics */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-2 text-xs font-bold uppercase text-slate-500 mb-2">
            <Cpu className="w-4 h-4 text-teal-600" />
            Runtime &amp; Compute
          </div>
          <p className="text-sm font-semibold">
            Python {cfg.diagnostics.python_version} · PyTorch {cfg.diagnostics.torch_version}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Accelerator: {cfg.diagnostics.cuda_available ? "CUDA GPU Available" : "CPU Mode (Laptop Feasible)"}
          </p>
        </div>

        <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-2 text-xs font-bold uppercase text-slate-500 mb-2">
            <HardDrive className="w-4 h-4 text-teal-600" />
            CV &amp; OCR Weights
          </div>
          <div className="flex items-center gap-2 text-xs">
            <span>YOLO11 ({cfg.diagnostics.yolo_weights_filename}):</span>
            <StatusBadge value={cfg.diagnostics.yolo_weights_present ? "ONLINE" : "OFFLINE"} />
          </div>
          <div className="flex items-center gap-2 text-xs mt-1.5">
            <span>EasyOCR Models:</span>
            <StatusBadge value={cfg.diagnostics.easyocr_weights_present ? "ONLINE" : "OFFLINE"} />
          </div>
        </div>

        <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-2 text-xs font-bold uppercase text-slate-500 mb-2">
            <Database className="w-4 h-4 text-teal-600" />
            Storage &amp; Privacy
          </div>
          <p className="text-sm font-semibold uppercase">{cfg.diagnostics.database_backend} Database</p>
          <p className="text-xs text-slate-500 mt-1">
            No face recognition · Retention: {cfg.evidence_retention_days} days
          </p>
        </div>
      </div>

      {/* Threshold Settings Form */}
      <form
        onSubmit={handleSave}
        className="p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-4"
      >
        <h3 className="text-sm font-bold text-slate-900 dark:text-white">Pipeline &amp; Alert Parameters</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
          <div>
            <label className="block font-semibold mb-1">Campus Name</label>
            <input
              disabled={!isAdmin}
              value={cfg.campus_name}
              onChange={(e) => setCfg({ ...cfg, campus_name: e.target.value })}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm disabled:opacity-60"
            />
          </div>
          <div>
            <label className="block font-semibold mb-1">YOLO Detection Confidence</label>
            <input
              type="number"
              step="0.05"
              min="0.1"
              max="0.95"
              disabled={!isAdmin}
              value={cfg.detection_conf_threshold}
              onChange={(e) => setCfg({ ...cfg, detection_conf_threshold: Number(e.target.value) })}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm disabled:opacity-60"
            />
          </div>
          <div>
            <label className="block font-semibold mb-1">OCR Minimum Confidence</label>
            <input
              type="number"
              step="0.05"
              min="0.1"
              max="0.99"
              disabled={!isAdmin}
              value={cfg.ocr_min_confidence}
              onChange={(e) => setCfg({ ...cfg, ocr_min_confidence: Number(e.target.value) })}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm disabled:opacity-60"
            />
          </div>
          <div>
            <label className="block font-semibold mb-1">Duplicate Suppression Cooldown (sec)</label>
            <input
              type="number"
              min="5"
              max="600"
              disabled={!isAdmin}
              value={cfg.duplicate_event_cooldown_sec}
              onChange={(e) => setCfg({ ...cfg, duplicate_event_cooldown_sec: Number(e.target.value) })}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm disabled:opacity-60"
            />
          </div>
          <div>
            <label className="block font-semibold mb-1">Evidence Retention (Days)</label>
            <input
              type="number"
              min="1"
              max="365"
              disabled={!isAdmin}
              value={cfg.evidence_retention_days}
              onChange={(e) => setCfg({ ...cfg, evidence_retention_days: Number(e.target.value) })}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm disabled:opacity-60"
            />
          </div>
          <div>
            <label className="block font-semibold mb-1">Missed Exit Threshold (Hours)</label>
            <input
              type="number"
              min="1"
              max="72"
              disabled={!isAdmin}
              value={cfg.missed_exit_threshold_hours}
              onChange={(e) => setCfg({ ...cfg, missed_exit_threshold_hours: Number(e.target.value) })}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm disabled:opacity-60"
            />
          </div>
        </div>

        {isAdmin && (
          <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-200 dark:border-slate-800">
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void handleCleanupEvidence()}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Purge Expired Evidence
              </button>
              <button
                type="button"
                onClick={() => void handleDemoAction("seed-demo")}
                className="px-3 py-2 rounded-lg text-xs font-semibold border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                Load Demo Seed Data
              </button>
              <button
                type="button"
                onClick={() => void handleDemoAction("clear-demo")}
                className="px-3 py-2 rounded-lg text-xs font-semibold border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 hover:bg-rose-50 dark:hover:bg-rose-950/30"
              >
                Clear Demo Seed Events
              </button>
            </div>

            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-semibold bg-teal-600 hover:bg-teal-700 text-white"
            >
              <Save className="w-3.5 h-3.5" />
              {saving ? "Saving..." : "Save Settings"}
            </button>
          </div>
        )}
      </form>

      {/* Admin User Management */}
      {isAdmin && (
        <div className="p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-4">
          <div className="flex items-center gap-2 text-sm font-bold">
            <Shield className="w-4 h-4 text-teal-600" />
            User Access Management (RBAC)
          </div>

          <form onSubmit={handleCreateUser} className="grid grid-cols-1 sm:grid-cols-5 gap-2.5">
            <input
              required
              value={newUsername}
              onChange={(e) => setNewUsername(e.target.value)}
              placeholder="Username"
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
            />
            <input
              required
              value={newFullName}
              onChange={(e) => setNewFullName(e.target.value)}
              placeholder="Full Name"
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
            />
            <select
              value={newRole}
              onChange={(e) => setNewRole(e.target.value as "operator" | "admin")}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
            >
              <option value="operator">Security Operator</option>
              <option value="admin">Campus Admin</option>
            </select>
            <input
              required
              type="password"
              minLength={6}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Password (min 6 chars)"
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
            />
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold px-3 py-2"
            >
              <UserPlus className="w-3.5 h-3.5" />
              Add User
            </button>
          </form>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500 uppercase">
                  <th className="py-2 pr-3">Username</th>
                  <th className="py-2 pr-3">Full Name</th>
                  <th className="py-2 pr-3">Role</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="py-2.5 pr-3 font-mono font-semibold">{u.username}</td>
                    <td className="py-2.5 pr-3">{u.full_name}</td>
                    <td className="py-2.5 pr-3 uppercase font-semibold text-teal-600 dark:text-teal-400">
                      {u.role}
                    </td>
                    <td className="py-2.5">
                      <StatusBadge value={u.is_active ? "ONLINE" : "OFFLINE"} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};

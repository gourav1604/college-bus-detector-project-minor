import React, { useCallback, useEffect, useState } from "react";
import { Check, CheckCheck, RefreshCw, ShieldAlert } from "lucide-react";
import { ApiError, apiRequest } from "../api/client";
import type { AlertItem } from "../api/types";
import { EmptyState, ErrorState, LoadingState, OfflineState } from "../components/StateViews";
import { StatusBadge } from "../components/StatusBadge";

export const AlertsPage: React.FC = () => {
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [ruleFilter, setRuleFilter] = useState("ALL");
  const [severityFilter, setSeverityFilter] = useState("ALL");

  const [loading, setLoading] = useState(true);
  const [offline, setOffline] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [checkingMissed, setCheckingMissed] = useState(false);
  const [noteById, setNoteById] = useState<Record<number, string>>({});

  const loadAlerts = useCallback(async () => {
    setError(null);
    const params = new URLSearchParams();
    if (statusFilter !== "ALL") params.set("status", statusFilter);
    if (ruleFilter !== "ALL") params.set("rule_code", ruleFilter);
    if (severityFilter !== "ALL") params.set("severity", severityFilter);

    try {
      const qs = params.toString();
      const rows = await apiRequest<AlertItem[]>(`/api/alerts${qs ? `?${qs}` : ""}`);
      setAlerts(rows);
      setOffline(false);
    } catch (err) {
      if (err instanceof ApiError && err.isOffline) {
        setOffline(true);
      } else {
        setError(err instanceof Error ? err.message : "Failed to load alerts.");
      }
    } finally {
      setLoading(false);
    }
  }, [statusFilter, ruleFilter, severityFilter]);

  useEffect(() => {
    void loadAlerts();
  }, [loadAlerts]);

  const handleMissedExitCheck = async () => {
    setCheckingMissed(true);
    setError(null);
    try {
      await apiRequest<AlertItem[]>("/api/alerts/evaluate-missed-exits", { method: "POST" });
      await loadAlerts();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to evaluate missed exits.");
    } finally {
      setCheckingMissed(false);
    }
  };

  const handleUpdateAlert = async (alertId: number, status: "ACKNOWLEDGED" | "RESOLVED") => {
    setError(null);
    try {
      await apiRequest<AlertItem>(`/api/alerts/${alertId}`, {
        method: "PATCH",
        body: JSON.stringify({
          status,
          resolution_note: noteById[alertId]?.trim() || null,
        }),
      });
      await loadAlerts();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update alert status.");
    }
  };

  if (loading) return <LoadingState label="Loading rule-based alerts..." />;
  if (offline) return <OfflineState onRetry={() => void loadAlerts()} />;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900 dark:text-white">Rule-Based Operational Alerts</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Deterministic alerts for unknown plates, repeated crossings, unusual hours, and possible missed exits
          </p>
        </div>
        <button
          type="button"
          onClick={() => void handleMissedExitCheck()}
          disabled={checkingMissed}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-slate-800"
        >
          <RefreshCw className={`w-3.5 h-3.5 text-teal-600 ${checkingMissed ? "animate-spin" : ""}`} />
          Run Missed-Exit Rule Check
        </button>
      </div>

      {/* Explicit Transparency Notice */}
      <div className="flex items-start gap-3 p-4 rounded-xl bg-amber-50/70 dark:bg-amber-950/20 border border-amber-200 dark:border-amber-800/70 text-xs text-amber-900 dark:text-amber-200">
        <ShieldAlert className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
        <div>
          <span className="font-bold">Rule-Based Alerts (Not AI Predictions):</span> Every alert below is
          triggered by explicit threshold rules (unmatched/low-confidence OCR, repeated crossings, outside
          operating hours, or overdue exit) and must be verified by gate security staff.
        </div>
      </div>

      {error && <ErrorState message={error} onRetry={() => void loadAlerts()} />}

      {/* Filters */}
      <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 grid grid-cols-1 sm:grid-cols-3 gap-3">
        <select
          aria-label="Filter by alert status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
        >
          <option value="ALL">All Statuses</option>
          <option value="OPEN">Open Only</option>
          <option value="ACKNOWLEDGED">Acknowledged</option>
          <option value="RESOLVED">Resolved</option>
        </select>

        <select
          aria-label="Filter by rule type"
          value={ruleFilter}
          onChange={(e) => setRuleFilter(e.target.value)}
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
        >
          <option value="ALL">All Rule Types</option>
          <option value="UNKNOWN_VEHICLE">Unknown Vehicle</option>
          <option value="LOW_CONFIDENCE_OCR">Low Confidence OCR</option>
          <option value="REPEATED_MOVEMENT">Repeated Movement</option>
          <option value="POSSIBLE_MISSED_EXIT">Possible Missed Exit</option>
          <option value="UNUSUAL_HOURS">Unusual Hours</option>
        </select>

        <select
          aria-label="Filter by severity"
          value={severityFilter}
          onChange={(e) => setSeverityFilter(e.target.value)}
          className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
        >
          <option value="ALL">All Severities</option>
          <option value="HIGH">High</option>
          <option value="MEDIUM">Medium</option>
          <option value="LOW">Low</option>
        </select>
      </div>

      {alerts.length === 0 ? (
        <EmptyState
          title="No Alerts Matching Filter"
          description="No rule-based alerts are currently flagged for the selected filters."
        />
      ) : (
        <div className="space-y-3">
          {alerts.map((al) => (
            <div
              key={al.id}
              className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm space-y-3"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <StatusBadge value={al.severity} />
                    <StatusBadge value={al.status} />
                    <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-[11px] font-mono text-slate-600 dark:text-slate-300">
                      RULE: {al.rule_code}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-teal-50 dark:bg-teal-950/50 text-[11px] font-semibold text-teal-700 dark:text-teal-300 border border-teal-200 dark:border-teal-800">
                      Rule-Based
                    </span>
                  </div>
                  <h3 className="text-sm font-bold text-slate-900 dark:text-white">{al.title}</h3>
                </div>
                <span className="text-xs font-mono tabular-nums text-slate-400">
                  {new Date(al.created_at).toLocaleString()}
                </span>
              </div>

              <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">{al.message}</p>

              {(al.acknowledged_by || al.resolution_note) && (
                <div className="text-xs text-slate-500 bg-slate-50 dark:bg-slate-950/50 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-800">
                  {al.acknowledged_by && (
                    <span>
                      Handled by <strong>{al.acknowledged_by}</strong>
                    </span>
                  )}
                  {al.resolution_note && <span> — “{al.resolution_note}”</span>}
                </div>
              )}

              {al.status !== "RESOLVED" && (
                <div className="flex flex-col sm:flex-row gap-2 pt-1">
                  <input
                    type="text"
                    value={noteById[al.id] || ""}
                    onChange={(e) => setNoteById({ ...noteById, [al.id]: e.target.value })}
                    placeholder="Optional verification / security note..."
                    className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-1.5 text-xs"
                  />
                  <div className="flex gap-2">
                    {al.status === "OPEN" && (
                      <button
                        type="button"
                        onClick={() => void handleUpdateAlert(al.id, "ACKNOWLEDGED")}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold border border-amber-300 dark:border-amber-700 text-amber-800 dark:text-amber-200 hover:bg-amber-50 dark:hover:bg-amber-950/30"
                      >
                        <Check className="w-3.5 h-3.5" />
                        Acknowledge
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => void handleUpdateAlert(al.id, "RESOLVED")}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold bg-teal-600 hover:bg-teal-700 text-white"
                    >
                      <CheckCheck className="w-3.5 h-3.5" />
                      Resolve
                    </button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

import React, { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowDownLeft,
  ArrowUpRight,
  Bus as BusIcon,
  Camera,
  CheckCircle,
  Info,
  RefreshCw,
} from "lucide-react";
import { ApiError, apiRequest } from "../api/client";
import type { Bus, DashboardOverview, GateEvent } from "../api/types";
import { EventReviewModal } from "../components/EventReviewModal";
import { EmptyState, ErrorState, LoadingState, OfflineState } from "../components/StateViews";
import { StatusBadge } from "../components/StatusBadge";

export const OverviewPage: React.FC = () => {
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [buses, setBuses] = useState<Bus[]>([]);
  const [loading, setLoading] = useState(true);
  const [offline, setOffline] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reviewingEvent, setReviewingEvent] = useState<GateEvent | null>(null);

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const [overview, allBuses] = await Promise.all([
        apiRequest<DashboardOverview>("/api/dashboard/overview"),
        apiRequest<Bus[]>("/api/buses"),
      ]);
      setData(overview);
      setBuses(allBuses);
      setOffline(false);
    } catch (err) {
      if (err instanceof ApiError && err.isOffline) {
        setOffline(true);
      } else {
        setError(err instanceof Error ? err.message : "Failed to load dashboard overview.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
    const id = window.setInterval(() => void loadData(), 10000);
    return () => window.clearInterval(id);
  }, [loadData]);

  const openReviewModal = async (eventId: number) => {
    try {
      const detail = await apiRequest<GateEvent>(`/api/events/${eventId}`);
      setReviewingEvent(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load event details.");
    }
  };

  if (loading) return <LoadingState label="Loading campus gate overview..." />;
  if (offline) return <OfflineState onRetry={() => void loadData()} />;
  if (error && !data) return <ErrorState message={error} onRetry={() => void loadData()} />;
  if (!data) return null;

  const maxBucketVal = Math.max(
    1,
    ...data.hourly_chart.map((b) => Math.max(b.entries, b.exits))
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900 dark:text-white">Campus Gate Overview</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Real-time bus fleet occupancy, gate crossings, and rule-based alerts
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void loadData()}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-slate-50 dark:hover:bg-slate-800"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
          <Link
            to="/live"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold bg-teal-600 hover:bg-teal-700 text-white"
          >
            Open Live Monitor
          </Link>
        </div>
      </div>

      {error && <ErrorState message={error} onRetry={() => void loadData()} />}

      {data.demo_records_present && (
        <div className="flex items-start gap-3 p-3.5 rounded-xl bg-sky-50 dark:bg-sky-950/30 border border-sky-200 dark:border-sky-800/70 text-xs text-sky-900 dark:text-sky-200">
          <Info className="w-4 h-4 text-sky-600 dark:text-sky-400 shrink-0 mt-0.5" />
          <div className="flex-1">
            <span className="font-semibold">Demo Seed Data Active:</span> Currently displaying{" "}
            <span className="font-mono font-bold">{data.demo_events_count}</span> explicitly labeled{" "}
            <span className="font-mono">DEMO_SEED</span> events alongside{" "}
            <span className="font-mono font-bold">{data.real_events_count}</span> video-pipeline events. You
            can filter by data source in Event Logs or clear demo seed events in Settings.
          </div>
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Today&apos;s Entries
            </span>
            <span className="p-2 rounded-lg bg-emerald-50 dark:bg-emerald-950/50 text-emerald-600 dark:text-emerald-400">
              <ArrowDownLeft className="w-4 h-4" />
            </span>
          </div>
          <p className="mt-3 text-3xl font-bold tabular-nums text-slate-900 dark:text-white">
            {data.today_entries}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Outside → Inside crossings</p>
        </div>

        <div className="p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Today&apos;s Exits
            </span>
            <span className="p-2 rounded-lg bg-amber-50 dark:bg-amber-950/50 text-amber-600 dark:text-amber-400">
              <ArrowUpRight className="w-4 h-4" />
            </span>
          </div>
          <p className="mt-3 text-3xl font-bold tabular-nums text-slate-900 dark:text-white">
            {data.today_exits}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Inside → Outside crossings</p>
        </div>

        <div className="p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Buses Inside Campus
            </span>
            <span className="p-2 rounded-lg bg-teal-50 dark:bg-teal-950/50 text-teal-600 dark:text-teal-400">
              <BusIcon className="w-4 h-4" />
            </span>
          </div>
          <p className="mt-3 text-3xl font-bold tabular-nums text-slate-900 dark:text-white">
            {data.buses_inside}{" "}
            <span className="text-base font-medium text-slate-400">/ {data.total_active_buses}</span>
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400 tabular-nums">
            {data.buses_outside} outside · {data.buses_unknown} unknown
          </p>
        </div>

        <div className="p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Needs Review / Alerts
            </span>
            <span className="p-2 rounded-lg bg-rose-50 dark:bg-rose-950/50 text-rose-600 dark:text-rose-400">
              <AlertTriangle className="w-4 h-4" />
            </span>
          </div>
          <p className="mt-3 text-3xl font-bold tabular-nums text-slate-900 dark:text-white">
            {data.pending_review_count}{" "}
            <span className="text-base font-medium text-rose-500">({data.open_alerts_count} open)</span>
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            <Link to="/alerts" className="text-teal-600 dark:text-teal-400 hover:underline font-medium">
              Review rule-based alerts →
            </Link>
          </p>
        </div>
      </div>

      {/* Chart + Live Bus Status */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-sm font-bold text-slate-900 dark:text-white">
                Today&apos;s Hourly Entry &amp; Exit Activity
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Computed from persisted gate crossing timestamps
              </p>
            </div>
            <div className="flex items-center gap-4 text-xs">
              <span className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-sm bg-emerald-500" /> Entry
              </span>
              <span className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-sm bg-amber-500" /> Exit
              </span>
            </div>
          </div>

          <div className="h-48 flex items-end gap-1.5 pt-4 border-b border-slate-200 dark:border-slate-800 pb-2 overflow-x-auto">
            {data.hourly_chart.map((bucket) => (
              <div key={bucket.label} className="flex-1 min-w-[24px] flex flex-col items-center gap-1 h-full justify-end group">
                <div className="flex items-end gap-0.5 h-36 w-full justify-center">
                  <div
                    title={`${bucket.label}: ${bucket.entries} entries`}
                    style={{ height: `${Math.max(bucket.entries > 0 ? 10 : 2, (bucket.entries / maxBucketVal) * 100)}%` }}
                    className={`w-2.5 rounded-t transition-all ${
                      bucket.entries > 0 ? "bg-emerald-500" : "bg-slate-200 dark:bg-slate-800"
                    }`}
                  />
                  <div
                    title={`${bucket.label}: ${bucket.exits} exits`}
                    style={{ height: `${Math.max(bucket.exits > 0 ? 10 : 2, (bucket.exits / maxBucketVal) * 100)}%` }}
                    className={`w-2.5 rounded-t transition-all ${
                      bucket.exits > 0 ? "bg-amber-500" : "bg-slate-200 dark:bg-slate-800"
                    }`}
                  />
                </div>
                <span className="text-[10px] font-mono text-slate-500 dark:text-slate-400">
                  {bucket.label.slice(0, 2)}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Live Bus Presence Board */}
        <div className="p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-bold text-slate-900 dark:text-white">Live Fleet Campus Status</h3>
            <Link to="/buses" className="text-xs font-semibold text-teal-600 dark:text-teal-400 hover:underline">
              Registry →
            </Link>
          </div>
          {data.bus_statuses.length === 0 ? (
            <EmptyState
              title="No Active Buses"
              description="Register buses in Bus Registry to track campus occupancy."
            />
          ) : (
            <div className="space-y-2.5 overflow-y-auto max-h-60 pr-1">
              {data.bus_statuses.map((bus) => (
                <div
                  key={bus.id}
                  className="flex items-center justify-between p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200/80 dark:border-slate-800"
                >
                  <div className="min-w-0">
                    <p className="text-xs font-bold text-slate-900 dark:text-slate-100">
                      {bus.bus_code} · <span className="font-mono">{bus.registration_number}</span>
                    </p>
                    <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate">{bus.route_name}</p>
                  </div>
                  <StatusBadge value={bus.current_status} />
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Camera Health + Recent Movement Table */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-bold text-slate-900 dark:text-white">Gate Cameras</h3>
            <Link to="/cameras" className="text-xs font-semibold text-teal-600 dark:text-teal-400 hover:underline">
              Configure →
            </Link>
          </div>
          {data.cameras.length === 0 ? (
            <EmptyState title="No Cameras" description="Add a gate camera to start monitoring footage." />
          ) : (
            <div className="space-y-2.5">
              {data.cameras.map((cam) => (
                <div
                  key={cam.id}
                  className="p-3 rounded-lg border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <Camera className="w-4 h-4 text-teal-600 shrink-0" />
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-slate-900 dark:text-slate-100 truncate">
                        {cam.name}
                      </p>
                      <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                        {cam.gate_location} · {cam.source_type.replace(/_/g, " ")}
                      </p>
                    </div>
                  </div>
                  <StatusBadge value={cam.status} />
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="lg:col-span-2 p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-bold text-slate-900 dark:text-white">Recent Gate Crossings</h3>
            <Link to="/events" className="text-xs font-semibold text-teal-600 dark:text-teal-400 hover:underline">
              Full Event Logs →
            </Link>
          </div>
          {data.recent_events.length === 0 ? (
            <EmptyState
              title="No Gate Events Recorded Yet"
              description="Upload a gate video in Live Monitor to detect bus crossings."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400 uppercase tracking-wider">
                    <th className="py-2.5 pr-3">Bus / Plate</th>
                    <th className="py-2.5 pr-3">Direction</th>
                    <th className="py-2.5 pr-3">Camera</th>
                    <th className="py-2.5 pr-3">Status</th>
                    <th className="py-2.5 pr-3">Time</th>
                    <th className="py-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                  {data.recent_events.map((ev) => (
                    <tr key={ev.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                      <td className="py-2.5 pr-3">
                        <div className="font-semibold text-slate-900 dark:text-slate-100">
                          {ev.bus_code || "UNKNOWN"}
                        </div>
                        <div className="font-mono text-[11px] text-slate-500">
                          {ev.resolved_plate_text || ev.original_ocr_text || "UNREADABLE"}
                        </div>
                      </td>
                      <td className="py-2.5 pr-3">
                        <StatusBadge value={ev.direction} />
                      </td>
                      <td className="py-2.5 pr-3 text-slate-600 dark:text-slate-300">
                        {ev.camera_name || ev.camera_code}
                      </td>
                      <td className="py-2.5 pr-3">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <StatusBadge value={ev.review_status} />
                          {ev.data_source === "DEMO_SEED" && <StatusBadge value="DEMO_SEED" />}
                        </div>
                      </td>
                      <td className="py-2.5 pr-3 font-mono tabular-nums text-slate-500">
                        {new Date(ev.occurred_at).toLocaleTimeString()}
                      </td>
                      <td className="py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => void openReviewModal(ev.id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-semibold border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
                        >
                          <CheckCircle className="w-3 h-3 text-teal-600" />
                          Inspect
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {reviewingEvent && (
        <EventReviewModal
          event={reviewingEvent}
          buses={buses}
          onClose={() => setReviewingEvent(null)}
          onReviewed={() => {
            setReviewingEvent(null);
            void loadData();
          }}
        />
      )}
    </div>
  );
};

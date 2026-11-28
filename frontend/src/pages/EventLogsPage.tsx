import React, { useCallback, useEffect, useState } from "react";
import { Download, Eye, Filter, Search } from "lucide-react";
import { ApiError, apiDownloadCsv, apiRequest } from "../api/client";
import type { Bus, Camera, GateEvent } from "../api/types";
import { EventReviewModal } from "../components/EventReviewModal";
import { EmptyState, ErrorState, LoadingState, OfflineState } from "../components/StateViews";
import { StatusBadge } from "../components/StatusBadge";

export const EventLogsPage: React.FC = () => {
  const [events, setEvents] = useState<GateEvent[]>([]);
  const [buses, setBuses] = useState<Bus[]>([]);
  const [cameras, setCameras] = useState<Camera[]>([]);

  const [search, setSearch] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [busId, setBusId] = useState("");
  const [cameraId, setCameraId] = useState("");
  const [direction, setDirection] = useState("ALL");
  const [reviewStatus, setReviewStatus] = useState("ALL");
  const [dataSource, setDataSource] = useState("ALL");

  const [loading, setLoading] = useState(true);
  const [offline, setOffline] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const [reviewingEvent, setReviewingEvent] = useState<GateEvent | null>(null);

  const buildQueryString = useCallback(() => {
    const params = new URLSearchParams();
    if (search.trim()) params.set("search", search.trim());
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    if (busId) params.set("bus_id", busId);
    if (cameraId) params.set("camera_id", cameraId);
    if (direction !== "ALL") params.set("direction", direction);
    if (reviewStatus !== "ALL") params.set("review_status", reviewStatus);
    if (dataSource !== "ALL") params.set("data_source", dataSource);
    return params.toString();
  }, [search, dateFrom, dateTo, busId, cameraId, direction, reviewStatus, dataSource]);

  const loadData = useCallback(async () => {
    setError(null);
    const qs = buildQueryString();
    try {
      const [evList, busList, camList] = await Promise.all([
        apiRequest<GateEvent[]>(`/api/events${qs ? `?${qs}` : ""}`),
        apiRequest<Bus[]>("/api/buses"),
        apiRequest<Camera[]>("/api/cameras"),
      ]);
      setEvents(evList);
      setBuses(busList);
      setCameras(camList);
      setOffline(false);
    } catch (err) {
      if (err instanceof ApiError && err.isOffline) {
        setOffline(true);
      } else {
        setError(err instanceof Error ? err.message : "Failed to fetch gate events.");
      }
    } finally {
      setLoading(false);
    }
  }, [buildQueryString]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleExportCsv = async () => {
    setExporting(true);
    setError(null);
    try {
      const qs = buildQueryString();
      await apiDownloadCsv(`/api/events/export.csv${qs ? `?${qs}` : ""}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV export failed.");
    } finally {
      setExporting(false);
    }
  };

  if (loading) return <LoadingState label="Loading searchable gate movement logs..." />;
  if (offline) return <OfflineState onRetry={() => void loadData()} />;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900 dark:text-white">Movement Event Logs</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Searchable crossing history with immutable OCR telemetry, audit trails, and CSV export
          </p>
        </div>

        <button
          type="button"
          onClick={() => void handleExportCsv()}
          disabled={exporting}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-sm font-semibold disabled:opacity-60"
        >
          <Download className="w-4 h-4" />
          {exporting ? "Exporting CSV..." : "Export Filtered CSV"}
        </button>
      </div>

      {error && <ErrorState message={error} onRetry={() => void loadData()} />}

      {/* Filter Toolbar */}
      <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-3">
        <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-500">
          <Filter className="w-3.5 h-3.5 text-teal-600" />
          Filter Gate Events
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Plate, Bus ID, or route..."
              className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs"
            />
          </div>

          <input
            type="date"
            aria-label="Date from"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
          />

          <input
            type="date"
            aria-label="Date to"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
          />

          <select
            aria-label="Filter by direction"
            value={direction}
            onChange={(e) => setDirection(e.target.value)}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
          >
            <option value="ALL">All Directions</option>
            <option value="ENTRY">ENTRY Only</option>
            <option value="EXIT">EXIT Only</option>
          </select>

          <select
            aria-label="Filter by bus"
            value={busId}
            onChange={(e) => setBusId(e.target.value)}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
          >
            <option value="">All Buses</option>
            {buses.map((b) => (
              <option key={b.id} value={b.id}>
                {b.bus_code} ({b.registration_number})
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by camera"
            value={cameraId}
            onChange={(e) => setCameraId(e.target.value)}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
          >
            <option value="">All Cameras</option>
            {cameras.map((c) => (
              <option key={c.id} value={c.id}>
                {c.camera_code} — {c.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by review status"
            value={reviewStatus}
            onChange={(e) => setReviewStatus(e.target.value)}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
          >
            <option value="ALL">All Review Statuses</option>
            <option value="AUTO_VERIFIED">Auto Verified</option>
            <option value="UNKNOWN_NEEDS_REVIEW">Unknown / Needs Review</option>
            <option value="NEEDS_REVIEW">Low Confidence / Review</option>
            <option value="MANUALLY_CORRECTED">Manually Corrected</option>
            <option value="CONFIRMED_UNKNOWN">Confirmed External</option>
            <option value="DISMISSED">Dismissed</option>
          </select>

          <select
            aria-label="Filter by data origin"
            value={dataSource}
            onChange={(e) => setDataSource(e.target.value)}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs"
          >
            <option value="ALL">All Origins</option>
            <option value="VIDEO_PIPELINE">Real Video Pipeline</option>
            <option value="SYNTHETIC_FIXTURE">Synthetic Fixture</option>
            <option value="DEMO_SEED">Demo Seed Records</option>
          </select>
        </div>
      </div>

      {/* Results Table */}
      {events.length === 0 ? (
        <EmptyState
          title="No Matching Gate Events"
          description="No recorded crossings match the active filters. Process a video in Live Monitor or relax filters."
        />
      ) : (
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="bg-slate-50 dark:bg-slate-950/60 border-b border-slate-200 dark:border-slate-800 uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  <th className="py-3 px-4">Timestamp</th>
                  <th className="py-3 px-4">Bus &amp; Plate</th>
                  <th className="py-3 px-4">Original OCR</th>
                  <th className="py-3 px-4">Direction</th>
                  <th className="py-3 px-4">Camera / Track</th>
                  <th className="py-3 px-4">Review &amp; Origin</th>
                  <th className="py-3 px-4 text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {events.map((ev) => (
                  <tr key={ev.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                    <td className="py-3 px-4 font-mono tabular-nums text-slate-600 dark:text-slate-300 whitespace-nowrap">
                      {new Date(ev.occurred_at).toLocaleString()}
                    </td>
                    <td className="py-3 px-4">
                      <div className="font-bold text-slate-900 dark:text-white">
                        {ev.bus_code || "UNKNOWN"}
                      </div>
                      <div className="font-mono text-slate-600 dark:text-slate-300">
                        {ev.resolved_plate_text || "UNREADABLE"}
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="font-mono text-slate-700 dark:text-slate-300">
                        {ev.original_ocr_text || "—"}
                      </div>
                      <div className="text-[11px] text-slate-400 tabular-nums">
                        {(ev.original_ocr_confidence * 100).toFixed(0)}% · {ev.match_method}
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge value={ev.direction} />
                    </td>
                    <td className="py-3 px-4">
                      <div className="text-slate-800 dark:text-slate-200">{ev.camera_name}</div>
                      <div className="text-[11px] font-mono text-slate-400">
                        Track {ev.temp_track_id !== null ? `T-${ev.temp_track_id}` : "N/A"} · F{ev.frame_number ?? "-"}
                      </div>
                    </td>
                    <td className="py-3 px-4 space-y-1">
                      <div className="flex items-center gap-1 flex-wrap">
                        <StatusBadge value={ev.review_status} />
                        <StatusBadge value={ev.data_source} />
                      </div>
                      {ev.audit_logs.length > 0 && (
                        <div className="text-[11px] text-sky-600 dark:text-sky-400">
                          {ev.audit_logs.length} audit entry
                        </div>
                      )}
                    </td>
                    <td className="py-3 px-4 text-right">
                      <button
                        type="button"
                        onClick={() => setReviewingEvent(ev)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-semibold border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
                      >
                        <Eye className="w-3.5 h-3.5 text-teal-600" />
                        Review
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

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

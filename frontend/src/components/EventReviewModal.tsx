import React, { useState } from "react";
import { CheckCircle2, History, ShieldAlert, X } from "lucide-react";
import { apiRequest } from "../api/client";
import type { Bus, GateEvent } from "../api/types";
import { StatusBadge } from "./StatusBadge";

interface Props {
  event: GateEvent;
  buses: Bus[];
  onClose: () => void;
  onReviewed: (updated: GateEvent) => void;
}

export const EventReviewModal: React.FC<Props> = ({ event, buses, onClose, onReviewed }) => {
  const [action, setAction] = useState<"CORRECT_BUS" | "CONFIRM_UNKNOWN" | "DISMISS_EVENT">("CORRECT_BUS");
  const [busId, setBusId] = useState<string>(event.bus_id ? String(event.bus_id) : "");
  const [correctedPlate, setCorrectedPlate] = useState<string>(event.resolved_plate_text || "");
  const [direction, setDirection] = useState<"ENTRY" | "EXIT">(event.direction);
  const [note, setNote] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const payload = {
        action,
        bus_id: action === "CORRECT_BUS" && busId ? Number(busId) : null,
        corrected_plate:
          action === "CORRECT_BUS" && !busId && correctedPlate.trim()
            ? correctedPlate.trim()
            : action === "CONFIRM_UNKNOWN" && correctedPlate.trim()
            ? correctedPlate.trim()
            : null,
        direction,
        note: note.trim() || null,
      };
      const updated = await apiRequest<GateEvent>(`/api/events/${event.id}/review`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      onReviewed(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save review decision.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 backdrop-blur-sm p-4">
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-2xl shadow-2xl max-w-4xl w-full max-h-[92vh] overflow-y-auto">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200 dark:border-slate-800 sticky top-0 bg-white dark:bg-slate-900 z-10">
          <div>
            <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100">
              Event Inspection & Manual Verification #{event.id}
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {event.camera_name || "Camera"} · Temporary Track{" "}
              <span className="font-mono">{event.temp_track_id !== null ? `T-${event.temp_track_id}` : "N/A"}</span> ·{" "}
              {new Date(event.occurred_at).toLocaleString()}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="p-2 rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Left column: Visual Evidence & Immutable Original OCR */}
          <div className="space-y-4">
            <div className="rounded-xl overflow-hidden border border-slate-200 dark:border-slate-700 bg-slate-950">
              {event.frame_evidence_url ? (
                <img
                  src={event.frame_evidence_url}
                  alt="Gate crossing evidence frame"
                  className="w-full h-56 object-contain"
                />
              ) : (
                <div className="h-44 flex items-center justify-center text-xs text-slate-400">
                  No frame evidence stored for this record ({event.data_source}).
                </div>
              )}
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/50">
                <p className="text-[11px] uppercase tracking-wider font-semibold text-slate-500 dark:text-slate-400">
                  Cropped Plate ROI
                </p>
                {event.plate_evidence_url ? (
                  <img
                    src={event.plate_evidence_url}
                    alt="Cropped license plate"
                    className="mt-2 h-14 w-full object-contain rounded border border-slate-300 dark:border-slate-700 bg-white"
                  />
                ) : (
                  <p className="mt-2 text-xs text-slate-500">No plate crop captured</p>
                )}
              </div>

              <div className="p-3 rounded-xl border border-amber-200 dark:border-amber-800/70 bg-amber-50/70 dark:bg-amber-950/20">
                <p className="text-[11px] uppercase tracking-wider font-semibold text-amber-800 dark:text-amber-300">
                  Original OCR (Immutable)
                </p>
                <p className="mt-1.5 font-mono text-sm font-bold text-slate-900 dark:text-slate-100">
                  {event.original_ocr_text || "UNREADABLE"}
                </p>
                <p className="text-xs text-slate-600 dark:text-slate-400 mt-1 tabular-nums">
                  Confidence: {(event.original_ocr_confidence * 100).toFixed(1)}% · Method: {event.match_method}
                </p>
              </div>
            </div>

            {/* Audit Trail */}
            <div className="p-4 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/40">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-300 mb-3">
                <History className="w-4 h-4 text-teal-600" />
                Audit Trail ({event.audit_logs.length})
              </div>
              {event.audit_logs.length === 0 ? (
                <p className="text-xs text-slate-500">No manual corrections have been made to this event.</p>
              ) : (
                <ul className="space-y-2.5 max-h-40 overflow-y-auto">
                  {event.audit_logs.map((log) => (
                    <li
                      key={log.id}
                      className="text-xs p-2.5 rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-slate-800 dark:text-slate-200">
                          {log.actor_username} · {log.action.replace(/_/g, " ")}
                        </span>
                        <span className="text-slate-400 tabular-nums">
                          {new Date(log.created_at).toLocaleString()}
                        </span>
                      </div>
                      <p className="text-slate-600 dark:text-slate-400 mt-1">
                        {log.previous_plate || "UNMATCHED"} → {log.new_plate || "UNMATCHED"} ({log.previous_review_status}{" "}
                        → {log.new_review_status})
                      </p>
                      {log.note && <p className="mt-1 italic text-slate-500">“{log.note}”</p>}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          {/* Right column: Staff Review Decision Form */}
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="flex items-center gap-2 flex-wrap">
              <StatusBadge value={event.direction} size="md" />
              <StatusBadge value={event.review_status} size="md" />
              <StatusBadge value={event.data_source} size="md" />
            </div>

            {error && (
              <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-300 flex items-center gap-2">
                <ShieldAlert className="w-4 h-4 shrink-0" />
                {error}
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5">
                Verification Action
              </label>
              <div className="grid grid-cols-1 gap-2">
                {[
                  { id: "CORRECT_BUS", label: "Assign / Correct Registered Bus" },
                  { id: "CONFIRM_UNKNOWN", label: "Confirm Unregistered / External Vehicle" },
                  { id: "DISMISS_EVENT", label: "Dismiss False Crossing" },
                ].map((opt) => (
                  <label
                    key={opt.id}
                    className={`flex items-center gap-2.5 p-2.5 rounded-lg border text-sm cursor-pointer transition ${
                      action === opt.id
                        ? "border-teal-600 bg-teal-50/70 dark:bg-teal-950/30 text-teal-900 dark:text-teal-200 font-medium"
                        : "border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300"
                    }`}
                  >
                    <input
                      type="radio"
                      name="reviewAction"
                      value={opt.id}
                      checked={action === opt.id}
                      onChange={() => setAction(opt.id as typeof action)}
                      className="accent-teal-600"
                    />
                    {opt.label}
                  </label>
                ))}
              </div>
            </div>

            {action === "CORRECT_BUS" && (
              <div className="space-y-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                    Select Registered Bus
                  </label>
                  <select
                    value={busId}
                    onChange={(e) => setBusId(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
                  >
                    <option value="">-- Match by plate below or select bus --</option>
                    {buses.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.bus_code} — {b.registration_number} ({b.route_name})
                      </option>
                    ))}
                  </select>
                </div>

                {!busId && (
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                      Or Enter Registered Plate Text
                    </label>
                    <input
                      type="text"
                      value={correctedPlate}
                      onChange={(e) => setCorrectedPlate(e.target.value)}
                      placeholder="e.g. MP04 AB 1234"
                      className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm font-mono uppercase"
                    />
                  </div>
                )}
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Crossing Direction
              </label>
              <select
                value={direction}
                onChange={(e) => setDirection(e.target.value as "ENTRY" | "EXIT")}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
              >
                <option value="ENTRY">ENTRY (Outside → Inside)</option>
                <option value="EXIT">EXIT (Inside → Outside)</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Review Note (Recorded in Audit Log)
              </label>
              <textarea
                rows={3}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Reason for correction or verification details..."
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
              />
            </div>

            <div className="pt-2 flex items-center justify-end gap-3">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 rounded-lg text-sm font-medium border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold bg-teal-600 hover:bg-teal-700 text-white disabled:opacity-60"
              >
                <CheckCircle2 className="w-4 h-4" />
                {submitting ? "Saving Audit Entry..." : "Save Review Decision"}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
};

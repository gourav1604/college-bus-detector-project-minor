import React, { useCallback, useEffect, useState } from "react";
import { ArrowLeftRight, Camera as CameraIcon, Plus, Save, Wifi, X } from "lucide-react";
import { ApiError, apiRequest } from "../api/client";
import type { Camera, RtspTestResponse } from "../api/types";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  OfflineState,
  PermissionDeniedState,
} from "../components/StateViews";
import { StatusBadge } from "../components/StatusBadge";
import { CalibrationValues, VirtualLineCanvas } from "../components/VirtualLineCanvas";
import { useAuth } from "../context/AuthContext";

export const CamerasPage: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";

  const [cameras, setCameras] = useState<Camera[]>([]);
  const [selectedCamId, setSelectedCamId] = useState<number | null>(null);
  const [calibration, setCalibration] = useState<CalibrationValues>({
    line_x1: 0.1,
    line_y1: 0.55,
    line_x2: 0.9,
    line_y2: 0.55,
    inside_ref_x: 0.5,
    inside_ref_y: 0.85,
  });
  const [margin, setMargin] = useState(0.025);

  const [loading, setLoading] = useState(true);
  const [offline, setOffline] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [savingCal, setSavingCal] = useState(false);
  const [rtspResult, setRtspResult] = useState<RtspTestResponse | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [newCode, setNewCode] = useState("");
  const [newName, setNewName] = useState("");
  const [newLoc, setNewLoc] = useState("");
  const [newType, setNewType] = useState<"RECORDED_VIDEO" | "RTSP" | "SYNTHETIC_DEMO">("RECORDED_VIDEO");
  const [newUri, setNewUri] = useState("");
  const [creating, setCreating] = useState(false);
  const [createErr, setCreateErr] = useState<string | null>(null);

  const selectedCamera = cameras.find((c) => c.id === selectedCamId) || null;

  const loadCameras = useCallback(async () => {
    setError(null);
    try {
      const list = await apiRequest<Camera[]>("/api/cameras");
      setCameras(list);
      if (list.length > 0) {
        setSelectedCamId((prev) => prev ?? list[0].id);
      }
      setOffline(false);
    } catch (err) {
      if (err instanceof ApiError && err.isOffline) {
        setOffline(true);
      } else {
        setError(err instanceof Error ? err.message : "Failed to load cameras.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadCameras();
  }, [loadCameras]);

  useEffect(() => {
    if (!selectedCamera) return;
    setCalibration({
      line_x1: selectedCamera.line_x1,
      line_y1: selectedCamera.line_y1,
      line_x2: selectedCamera.line_x2,
      line_y2: selectedCamera.line_y2,
      inside_ref_x: selectedCamera.inside_ref_x,
      inside_ref_y: selectedCamera.inside_ref_y,
    });
    setMargin(selectedCamera.hysteresis_margin);
    setRtspResult(null);
  }, [selectedCamera]);

  const handleFlipInsideZone = () => {
    const midX = (calibration.line_x1 + calibration.line_x2) / 2;
    const midY = (calibration.line_y1 + calibration.line_y2) / 2;
    const nx = Math.max(0.05, Math.min(0.95, 2 * midX - calibration.inside_ref_x));
    const ny = Math.max(0.05, Math.min(0.95, 2 * midY - calibration.inside_ref_y));
    setCalibration({
      ...calibration,
      inside_ref_x: Number(nx.toFixed(3)),
      inside_ref_y: Number(ny.toFixed(3)),
    });
  };

  const handleSaveCalibration = async () => {
    if (!selectedCamera) return;
    setSavingCal(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await apiRequest<Camera>(`/api/cameras/${selectedCamera.id}/calibration`, {
        method: "PUT",
        body: JSON.stringify({ ...calibration, hysteresis_margin: margin }),
      });
      setCameras((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
      setNotice(`Saved virtual gate line calibration for ${updated.camera_code}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save calibration.");
    } finally {
      setSavingCal(false);
    }
  };

  const handleTestRtsp = async () => {
    if (!selectedCamera) return;
    setError(null);
    try {
      const res = await apiRequest<RtspTestResponse>(`/api/cameras/${selectedCamera.id}/test-rtsp`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setRtspResult(res);
      await loadCameras();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to test RTSP stream.");
    }
  };

  const handleCreateCamera = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreateErr(null);
    setCreating(true);
    try {
      const created = await apiRequest<Camera>("/api/cameras", {
        method: "POST",
        body: JSON.stringify({
          camera_code: newCode.trim(),
          name: newName.trim(),
          gate_location: newLoc.trim(),
          source_type: newType,
          source_uri: newType === "RTSP" ? newUri.trim() : null,
        }),
      });
      setModalOpen(false);
      setNewCode("");
      setNewName("");
      setNewLoc("");
      setNewUri("");
      setCameras((prev) => [...prev, created]);
      setSelectedCamId(created.id);
    } catch (err) {
      setCreateErr(err instanceof Error ? err.message : "Failed to create camera.");
    } finally {
      setCreating(false);
    }
  };

  if (loading) return <LoadingState label="Loading gate cameras..." />;
  if (offline) return <OfflineState onRetry={() => void loadCameras()} />;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900 dark:text-white">
            Cameras &amp; Virtual Gate Calibration
          </h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Configure gate inputs and drag the virtual crossing line &amp; Inside Campus zone
          </p>
        </div>
        {isAdmin && (
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-sm font-semibold"
          >
            <Plus className="w-4 h-4" />
            Add Camera
          </button>
        )}
      </div>

      {!isAdmin && (
        <PermissionDeniedState message="Signed in as Security Operator. Only Administrators can register cameras or modify virtual-line geometry." />
      )}

      {error && <ErrorState message={error} onRetry={() => void loadCameras()} />}
      {notice && (
        <div className="p-3 rounded-xl bg-teal-50 dark:bg-teal-950/30 border border-teal-200 dark:border-teal-800 text-xs text-teal-900 dark:text-teal-200">
          {notice}
        </div>
      )}

      {cameras.length === 0 ? (
        <EmptyState
          title="No Cameras Registered"
          description="Add your first campus gate camera to calibrate its virtual crossing line."
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Camera List */}
          <div className="space-y-3">
            {cameras.map((cam) => (
              <button
                key={cam.id}
                type="button"
                onClick={() => setSelectedCamId(cam.id)}
                className={`w-full text-left p-4 rounded-xl border transition ${
                  selectedCamId === cam.id
                    ? "border-teal-600 bg-teal-50/60 dark:bg-teal-950/20 shadow-sm"
                    : "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:border-slate-300"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 font-bold text-sm text-slate-900 dark:text-white">
                    <CameraIcon className="w-4 h-4 text-teal-600" />
                    {cam.camera_code}
                  </div>
                  <StatusBadge value={cam.status} />
                </div>
                <p className="text-sm font-medium text-slate-700 dark:text-slate-200 mt-1">{cam.name}</p>
                <p className="text-xs text-slate-500 mt-0.5">{cam.gate_location}</p>
                {cam.masked_source_uri && (
                  <p className="text-[11px] font-mono text-slate-400 mt-1.5 truncate">
                    Source: {cam.masked_source_uri}
                  </p>
                )}
              </button>
            ))}
          </div>

          {/* Interactive Calibrator */}
          {selectedCamera && (
            <div className="lg:col-span-2 p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-slate-900 dark:text-white">
                    Virtual Line Calibrator — {selectedCamera.name}
                  </h3>
                  <p className="text-xs text-slate-500">
                    {isAdmin
                      ? "Drag the teal endpoints or the green INSIDE CAMPUS badge to calibrate direction."
                      : "View-only calibration preview."}
                  </p>
                </div>

                {selectedCamera.source_type === "RTSP" && (
                  <button
                    type="button"
                    onClick={() => void handleTestRtsp()}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
                  >
                    <Wifi className="w-3.5 h-3.5 text-teal-600" />
                    Test RTSP Stream
                  </button>
                )}
              </div>

              {rtspResult && (
                <div
                  className={`p-3 rounded-lg text-xs border ${
                    rtspResult.reachable
                      ? "bg-emerald-50 dark:bg-emerald-950/30 border-emerald-200 text-emerald-800 dark:text-emerald-200"
                      : "bg-rose-50 dark:bg-rose-950/30 border-rose-200 text-rose-800 dark:text-rose-200"
                  }`}
                >
                  <span className="font-mono">{rtspResult.masked_url}:</span> {rtspResult.message}
                </div>
              )}

              <VirtualLineCanvas
                imageUrl={selectedCamera.preview_url}
                calibration={calibration}
                editable={isAdmin}
                onChange={setCalibration}
              />

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 items-center">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300 mb-1">
                    Jitter Hysteresis Margin: <span className="font-mono">{margin.toFixed(3)}</span>
                  </label>
                  <input
                    type="range"
                    min={0.005}
                    max={0.1}
                    step={0.005}
                    disabled={!isAdmin}
                    value={margin}
                    onChange={(e) => setMargin(Number(e.target.value))}
                    className="w-full accent-teal-600"
                  />
                </div>

                {isAdmin && (
                  <div className="flex items-center justify-end gap-2">
                    <button
                      type="button"
                      onClick={handleFlipInsideZone}
                      className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-semibold border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
                    >
                      <ArrowLeftRight className="w-3.5 h-3.5" />
                      Flip Inside / Outside
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleSaveCalibration()}
                      disabled={savingCal}
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-semibold bg-teal-600 hover:bg-teal-700 text-white disabled:opacity-60"
                    >
                      <Save className="w-3.5 h-3.5" />
                      {savingCal ? "Saving..." : "Save Calibration"}
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 backdrop-blur-sm p-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-2xl shadow-2xl max-w-md w-full">
            <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200 dark:border-slate-800">
              <h3 className="text-base font-bold">Register Gate Camera</h3>
              <button type="button" onClick={() => setModalOpen(false)}>
                <X className="w-4 h-4 text-slate-400" />
              </button>
            </div>
            <form onSubmit={handleCreateCamera} className="p-6 space-y-4">
              {createErr && (
                <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 text-xs text-rose-700">
                  {createErr}
                </div>
              )}
              <div>
                <label className="block text-xs font-semibold mb-1">Camera Code *</label>
                <input
                  required
                  value={newCode}
                  onChange={(e) => setNewCode(e.target.value)}
                  placeholder="CAM-GATE-03"
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm font-mono uppercase"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold mb-1">Camera Name *</label>
                <input
                  required
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="South Hostel Gate"
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold mb-1">Gate Location *</label>
                <input
                  required
                  value={newLoc}
                  onChange={(e) => setNewLoc(e.target.value)}
                  placeholder="South Gate Entry"
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold mb-1">Input Source Type</label>
                <select
                  value={newType}
                  onChange={(e) => setNewType(e.target.value as typeof newType)}
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm"
                >
                  <option value="RECORDED_VIDEO">Recorded Video File</option>
                  <option value="RTSP">Live RTSP CCTV Stream</option>
                  <option value="SYNTHETIC_DEMO">Synthetic Demo Fixture</option>
                </select>
              </div>
              {newType === "RTSP" && (
                <div>
                  <label className="block text-xs font-semibold mb-1">
                    RTSP Stream URL (credentials masked in UI/logs)
                  </label>
                  <input
                    required
                    value={newUri}
                    onChange={(e) => setNewUri(e.target.value)}
                    placeholder="rtsp://user:pass@192.168.1.100:554/stream1"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs font-mono"
                  />
                </div>
              )}
              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="px-4 py-2 rounded-lg text-sm border border-slate-300 dark:border-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creating}
                  className="px-4 py-2 rounded-lg text-sm font-semibold bg-teal-600 hover:bg-teal-700 text-white"
                >
                  {creating ? "Creating..." : "Create Camera"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

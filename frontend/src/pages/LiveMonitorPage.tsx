import React, { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Film,
  Play,
  RefreshCw,
  Square,
  Upload,
  Video,
} from "lucide-react";
import { ApiError, apiRequest } from "../api/client";
import type { Camera, GateEvent, VideoJob } from "../api/types";
import { EmptyState, ErrorState, LoadingState, OfflineState } from "../components/StateViews";
import { StatusBadge } from "../components/StatusBadge";
import { VirtualLineCanvas } from "../components/VirtualLineCanvas";

export const LiveMonitorPage: React.FC = () => {
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [selectedCamId, setSelectedCamId] = useState<number | null>(null);
  const [jobs, setJobs] = useState<VideoJob[]>([]);
  const [activeJob, setActiveJob] = useState<VideoJob | null>(null);
  const [recentCamEvents, setRecentCamEvents] = useState<GateEvent[]>([]);

  const [pipelineMode, setPipelineMode] = useState<"yolo_easyocr" | "synthetic_fixture">("synthetic_fixture");
  const [rtspOverride, setRtspOverride] = useState("");
  const [uploading, setUploading] = useState(false);
  const [loadingSample, setLoadingSample] = useState(false);
  const [startingJob, setStartingJob] = useState(false);

  const [loading, setLoading] = useState(true);
  const [offline, setOffline] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const selectedCamera = cameras.find((c) => c.id === selectedCamId) || null;

  const fetchInitial = useCallback(async () => {
    setError(null);
    try {
      const [cams, allJobs] = await Promise.all([
        apiRequest<Camera[]>("/api/cameras"),
        apiRequest<VideoJob[]>("/api/jobs?limit=20"),
      ]);
      setCameras(cams);
      setJobs(allJobs);
      if (cams.length > 0) {
        setSelectedCamId((prev) => prev ?? cams[0].id);
      }
      setOffline(false);
    } catch (err) {
      if (err instanceof ApiError && err.isOffline) {
        setOffline(true);
      } else {
        setError(err instanceof Error ? err.message : "Failed to load cameras and jobs.");
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchInitial();
  }, [fetchInitial]);

  const loadCameraContext = useCallback(async (camId: number) => {
    try {
      const [camJobs, camEvents] = await Promise.all([
        apiRequest<VideoJob[]>(`/api/jobs?camera_id=${camId}&limit=10`),
        apiRequest<GateEvent[]>(`/api/events?camera_id=${camId}&limit=8`),
      ]);
      setJobs(camJobs);
      setRecentCamEvents(camEvents);
      if (camJobs.length > 0) {
        setActiveJob((prev) => {
          const running = camJobs.find((j) => j.status === "RUNNING" || j.status === "PENDING");
          if (running) return running;
          if (prev && prev.camera_id === camId) {
            return camJobs.find((j) => j.id === prev.id) || camJobs[0];
          }
          return camJobs[0];
        });
      } else {
        setActiveJob(null);
      }
    } catch {
      // ignore transient poll failure
    }
  }, []);

  useEffect(() => {
    if (selectedCamId !== null) {
      void loadCameraContext(selectedCamId);
    }
  }, [selectedCamId, loadCameraContext]);

  // Fast polling while a job is PENDING or RUNNING
  useEffect(() => {
    if (!activeJob || (activeJob.status !== "RUNNING" && activeJob.status !== "PENDING")) {
      return;
    }
    const timer = window.setInterval(async () => {
      try {
        const updated = await apiRequest<VideoJob>(`/api/jobs/${activeJob.id}`);
        setActiveJob(updated);
        setJobs((prev) => prev.map((j) => (j.id === updated.id ? updated : j)));
        if (updated.status !== "RUNNING" && updated.status !== "PENDING" && selectedCamId !== null) {
          void loadCameraContext(selectedCamId);
          void fetchInitial();
        }
      } catch {
        // ignore poll error
      }
    }, 450);
    return () => window.clearInterval(timer);
  }, [activeJob, selectedCamId, loadCameraContext, fetchInitial]);

  const handleVideoUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !selectedCamera) return;
    setError(null);
    setNotice(null);
    setUploading(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const updatedCam = await apiRequest<Camera>(`/api/cameras/${selectedCamera.id}/upload-video`, {
        method: "POST",
        body: formData,
      });
      setCameras((prev) => prev.map((c) => (c.id === updatedCam.id ? updatedCam : c)));
      setNotice(`Uploaded '${file.name}' successfully. Ready to start detection.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to upload video file.");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleLoadSampleClip = async () => {
    if (!selectedCamera) return;
    setError(null);
    setNotice(null);
    setLoadingSample(true);
    try {
      const updatedCam = await apiRequest<Camera>(`/api/cameras/${selectedCamera.id}/load-sample-video`, {
        method: "POST",
      });
      setCameras((prev) => prev.map((c) => (c.id === updatedCam.id ? updatedCam : c)));
      setPipelineMode("synthetic_fixture");
      setNotice(
        "Generated deterministic synthetic gate MP4 clip (for validating crossing, tracking & event logic)."
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate sample video.");
    } finally {
      setLoadingSample(false);
    }
  };

  const handleStartJob = async () => {
    if (!selectedCamera) return;
    setError(null);
    setNotice(null);
    setStartingJob(true);
    try {
      const job = await apiRequest<VideoJob>("/api/jobs", {
        method: "POST",
        body: JSON.stringify({
          camera_id: selectedCamera.id,
          pipeline_mode: pipelineMode,
          rtsp_url: rtspOverride.trim() || null,
          max_frames: rtspOverride.trim() ? 300 : null,
        }),
      });
      setActiveJob(job);
      setJobs((prev) => [job, ...prev]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start video processing job.");
    } finally {
      setStartingJob(false);
    }
  };

  const handleCancelJob = async () => {
    if (!activeJob) return;
    try {
      const cancelled = await apiRequest<VideoJob>(`/api/jobs/${activeJob.id}/cancel`, {
        method: "POST",
      });
      setActiveJob(cancelled);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to cancel job.");
    }
  };

  if (loading) return <LoadingState label="Loading live gate monitor..." />;
  if (offline) return <OfflineState onRetry={() => void fetchInitial()} />;

  if (cameras.length === 0) {
    return (
      <EmptyState
        title="No Gate Cameras Configured"
        description="Configure at least one camera in the Cameras section before launching live or recorded video monitoring."
      />
    );
  }

  const previewImageUrl = activeJob?.latest_frame_url
    ? `${activeJob.latest_frame_url}?f=${activeJob.processed_frames}`
    : selectedCamera?.preview_url || null;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900 dark:text-white">Live Gate Monitor</h2>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Process recorded gate footage or RTSP feeds with bounding boxes, ByteTrack IDs, and virtual-line crossings
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <label htmlFor="camera-select" className="text-xs font-semibold text-slate-600 dark:text-slate-300">
            Camera:
          </label>
          <select
            id="camera-select"
            value={selectedCamId ?? ""}
            onChange={(e) => setSelectedCamId(Number(e.target.value))}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm font-medium"
          >
            {cameras.map((cam) => (
              <option key={cam.id} value={cam.id}>
                {cam.camera_code} — {cam.name}
              </option>
            ))}
          </select>
          {selectedCamera && <StatusBadge value={selectedCamera.status} size="md" />}
        </div>
      </div>

      {error && <ErrorState message={error} onRetry={() => setError(null)} />}

      {notice && (
        <div className="p-3.5 rounded-xl bg-teal-50 dark:bg-teal-950/30 border border-teal-200 dark:border-teal-800 text-xs text-teal-900 dark:text-teal-200">
          {notice}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        {/* Main Live Video & Overlay Canvas */}
        <div className="xl:col-span-2 space-y-4">
          {selectedCamera && (
            <VirtualLineCanvas
              imageUrl={previewImageUrl}
              calibration={{
                line_x1: selectedCamera.line_x1,
                line_y1: selectedCamera.line_y1,
                line_x2: selectedCamera.line_x2,
                line_y2: selectedCamera.line_y2,
                inside_ref_x: selectedCamera.inside_ref_x,
                inside_ref_y: selectedCamera.inside_ref_y,
              }}
              tracks={activeJob?.live_telemetry?.active_tracks || []}
              lastCrossing={activeJob?.live_telemetry?.last_crossing || null}
            />
          )}

          {/* Processing Progress & Telemetry Strip */}
          {activeJob && (
            <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <StatusBadge value={activeJob.status} size="md" />
                  <span className="text-xs font-mono text-slate-500">
                    {activeJob.source_label} · {activeJob.pipeline_mode}
                  </span>
                </div>
                <div className="flex items-center gap-4 text-xs tabular-nums text-slate-600 dark:text-slate-300">
                  <span>
                    Frames: <strong>{activeJob.processed_frames}</strong> / {activeJob.total_frames || "?"}
                  </span>
                  <span>
                    Speed: <strong>{activeJob.processing_fps.toFixed(1)} FPS</strong>
                  </span>
                  <span>
                    Detections: <strong>{activeJob.detections_count}</strong>
                  </span>
                  <span>
                    Events: <strong>{activeJob.events_created_count}</strong>
                  </span>
                </div>
              </div>

              <div className="w-full h-2.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                <div
                  className={`h-full transition-all duration-300 ${
                    activeJob.status === "FAILED"
                      ? "bg-rose-500"
                      : activeJob.status === "CANCELLED"
                      ? "bg-slate-400"
                      : "bg-teal-600"
                  }`}
                  style={{ width: `${Math.min(100, activeJob.progress_pct)}%` }}
                />
              </div>

              {activeJob.error_message && (
                <div className="flex items-start gap-2 p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-800 dark:text-rose-200">
                  <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                  <div>
                    <p className="font-semibold">Pipeline Error</p>
                    <p className="mt-0.5">{activeJob.error_message}</p>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Right Column: Controls & Recent Camera Crossings */}
        <div className="space-y-4">
          <div className="p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-4">
            <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <Video className="w-4 h-4 text-teal-600" />
              Video Input &amp; Pipeline Controls
            </h3>

            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300">
                1. Upload Recorded Gate Footage (.mp4, .avi, .mov)
              </label>
              <label className="flex items-center justify-center gap-2 w-full px-3 py-2.5 rounded-lg border border-dashed border-slate-300 dark:border-slate-700 hover:border-teal-500 text-xs font-semibold cursor-pointer bg-slate-50 dark:bg-slate-950">
                <Upload className="w-4 h-4 text-teal-600" />
                <span>{uploading ? "Validating & Uploading..." : "Choose Video File"}</span>
                <input
                  type="file"
                  accept=".mp4,.avi,.mov,.mkv,video/*"
                  className="hidden"
                  onChange={handleVideoUpload}
                  disabled={uploading}
                />
              </label>

              <button
                type="button"
                onClick={() => void handleLoadSampleClip()}
                disabled={loadingSample}
                className="w-full inline-flex items-center justify-center gap-2 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-60"
              >
                <Film className="w-3.5 h-3.5 text-teal-600" />
                {loadingSample ? "Generating Clip..." : "Generate Synthetic Gate Demo MP4"}
              </button>
            </div>

            <div>
              <label htmlFor="pipeline-mode" className="block text-xs font-semibold text-slate-600 dark:text-slate-300 mb-1">
                2. Detection &amp; OCR Pipeline Mode
              </label>
              <select
                id="pipeline-mode"
                value={pipelineMode}
                onChange={(e) => setPipelineMode(e.target.value as typeof pipelineMode)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs font-medium"
              >
                <option value="synthetic_fixture">
                  Synthetic Fixture (OpenCV + ByteTrack Logic Demo — No Weights)
                </option>
                <option value="yolo_easyocr">
                  YOLO11 + EasyOCR (Requires Downloaded Weights)
                </option>
              </select>
            </div>

            <div>
              <label htmlFor="rtsp-override" className="block text-xs font-semibold text-slate-600 dark:text-slate-300 mb-1">
                Optional Live RTSP Stream URL
              </label>
              <input
                id="rtsp-override"
                type="text"
                value={rtspOverride}
                onChange={(e) => setRtspOverride(e.target.value)}
                placeholder="rtsp://user:pass@192.168.1.50:554/stream"
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs font-mono"
              />
            </div>

            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void handleStartJob()}
                disabled={
                  startingJob ||
                  activeJob?.status === "RUNNING" ||
                  (!selectedCamera?.has_source_configured && !rtspOverride.trim())
                }
                className="flex-1 inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold disabled:opacity-50"
              >
                <Play className="w-4 h-4" />
                {startingJob ? "Starting..." : "Start Detection"}
              </button>

              {(activeJob?.status === "RUNNING" || activeJob?.status === "PENDING") && (
                <button
                  type="button"
                  onClick={() => void handleCancelJob()}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold"
                >
                  <Square className="w-3.5 h-3.5" />
                  Stop
                </button>
              )}
            </div>
          </div>

          {/* Camera Event Feed */}
          <div className="p-5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900 dark:text-white">
                Camera Crossing Feed ({recentCamEvents.length})
              </h3>
              <button
                type="button"
                onClick={() => selectedCamId && void loadCameraContext(selectedCamId)}
                className="text-slate-400 hover:text-slate-600"
                title="Refresh feed"
              >
                <RefreshCw className="w-3.5 h-3.5" />
              </button>
            </div>
            {recentCamEvents.length === 0 ? (
              <p className="text-xs text-slate-500">
                No crossings recorded yet for this camera. Run detection on a video to generate events.
              </p>
            ) : (
              <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                {recentCamEvents.map((ev) => (
                  <div
                    key={ev.id}
                    className="p-2.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/40 text-xs flex items-center justify-between gap-2"
                  >
                    <div>
                      <div className="font-semibold text-slate-900 dark:text-slate-100">
                        {ev.bus_code || "UNKNOWN"} ·{" "}
                        <span className="font-mono">{ev.resolved_plate_text || "UNREADABLE"}</span>
                      </div>
                      <div className="text-[11px] text-slate-500 mt-0.5">
                        Track T-{ev.temp_track_id ?? "-"} · Conf {(ev.original_ocr_confidence * 100).toFixed(0)}%
                      </div>
                    </div>
                    <div className="flex flex-col items-end gap-1">
                      <StatusBadge value={ev.direction} />
                      <StatusBadge value={ev.review_status} />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {jobs.length > 0 && (
            <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
              <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">
                Recent Camera Jobs
              </h4>
              <div className="space-y-1.5 max-h-40 overflow-y-auto">
                {jobs.slice(0, 6).map((j) => (
                  <button
                    key={j.id}
                    type="button"
                    onClick={() => setActiveJob(j)}
                    className={`w-full text-left px-2.5 py-2 rounded-lg text-xs border flex items-center justify-between ${
                      activeJob?.id === j.id
                        ? "border-teal-500 bg-teal-50/50 dark:bg-teal-950/30"
                        : "border-slate-200 dark:border-slate-800 hover:bg-slate-50 dark:hover:bg-slate-800"
                    }`}
                  >
                    <span className="truncate pr-2 font-mono">{j.source_label}</span>
                    <StatusBadge value={j.status} />
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

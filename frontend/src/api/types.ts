export type UserRole = "admin" | "operator";

export interface User {
  id: number;
  username: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export type CampusPresence = "INSIDE" | "OUTSIDE" | "UNKNOWN";

export interface Bus {
  id: number;
  bus_code: string;
  registration_number: string;
  normalized_plate: string;
  route_name: string;
  driver_name: string | null;
  capacity: number | null;
  is_active: boolean;
  notes: string | null;
  current_status: CampusPresence;
  last_event_at: string | null;
  last_camera_name: string | null;
  created_at: string;
  updated_at: string;
}

export interface Camera {
  id: number;
  camera_code: string;
  name: string;
  gate_location: string;
  source_type: "RECORDED_VIDEO" | "RTSP" | "SYNTHETIC_DEMO";
  masked_source_uri: string | null;
  has_source_configured: boolean;
  line_x1: number;
  line_y1: number;
  line_x2: number;
  line_y2: number;
  inside_ref_x: number;
  inside_ref_y: number;
  hysteresis_margin: number;
  is_active: boolean;
  status: string;
  preview_url: string | null;
  created_at: string;
  updated_at: string;
}

export interface RtspTestResponse {
  reachable: boolean;
  masked_url: string | null;
  message: string;
}

export interface LiveTrackBox {
  track_id: number;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  conf: number;
}

export interface LiveTelemetry {
  frame_number: number;
  detector_mode: string;
  active_tracks: LiveTrackBox[];
  last_crossing: {
    direction: "ENTRY" | "EXIT";
    track_id: number;
    bus_code: string;
    plate: string;
    frame_number: number;
  } | null;
  suppressed_duplicates: number;
}

export interface VideoJob {
  id: number;
  job_uuid: string;
  camera_id: number;
  camera_name: string | null;
  source_type: string;
  source_label: string;
  pipeline_mode: string;
  status: "PENDING" | "RUNNING" | "COMPLETED" | "FAILED" | "CANCELLED";
  progress_pct: number;
  total_frames: number;
  processed_frames: number;
  processing_fps: number;
  detections_count: number;
  events_created_count: number;
  latest_frame_url: string | null;
  annotated_video_url: string | null;
  live_telemetry: LiveTelemetry | null;
  error_message: string | null;
  cancel_requested: boolean;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface EventAuditLog {
  id: number;
  event_id: number;
  actor_username: string;
  action: string;
  previous_bus_id: number | null;
  new_bus_id: number | null;
  previous_plate: string | null;
  new_plate: string | null;
  previous_direction: string | null;
  new_direction: string | null;
  previous_review_status: string | null;
  new_review_status: string | null;
  note: string | null;
  created_at: string;
}

export interface GateEvent {
  id: number;
  event_uuid: string;
  camera_id: number;
  camera_code: string | null;
  camera_name: string | null;
  job_id: number | null;
  bus_id: number | null;
  bus_code: string | null;
  bus_route: string | null;
  direction: "ENTRY" | "EXIT";
  occurred_at: string;
  temp_track_id: number | null;
  frame_number: number | null;
  original_ocr_text: string | null;
  original_ocr_normalized: string | null;
  original_ocr_confidence: number;
  resolved_plate_text: string | null;
  match_method: string;
  review_status: string;
  data_source: string;
  frame_evidence_url: string | null;
  plate_evidence_url: string | null;
  duplicate_suppressed_count: number;
  notes: string | null;
  created_at: string;
  audit_logs: EventAuditLog[];
}

export interface AlertItem {
  id: number;
  rule_code: string;
  severity: "HIGH" | "MEDIUM" | "LOW";
  title: string;
  message: string;
  is_rule_based: boolean;
  bus_id: number | null;
  bus_code: string | null;
  camera_id: number | null;
  camera_name: string | null;
  event_id: number | null;
  status: "OPEN" | "ACKNOWLEDGED" | "RESOLVED";
  acknowledged_by: string | null;
  resolution_note: string | null;
  created_at: string;
  updated_at: string;
}

export interface HourlyBucket {
  label: string;
  entries: number;
  exits: number;
}

export interface DashboardOverview {
  campus_name: string;
  today_entries: number;
  today_exits: number;
  total_active_buses: number;
  buses_inside: number;
  buses_outside: number;
  buses_unknown: number;
  pending_review_count: number;
  open_alerts_count: number;
  demo_records_present: boolean;
  demo_events_count: number;
  real_events_count: number;
  hourly_chart: HourlyBucket[];
  recent_events: GateEvent[];
  bus_statuses: Bus[];
  cameras: Camera[];
}

export interface SettingsDiagnostics {
  python_version: string;
  torch_version: string;
  cuda_available: boolean;
  database_backend: string;
  yolo_weights_present: boolean;
  yolo_weights_filename: string;
  easyocr_weights_present: boolean;
  synthetic_fixture_mode_available: boolean;
}

export interface SystemSettings {
  campus_name: string;
  detection_conf_threshold: number;
  ocr_min_confidence: number;
  duplicate_event_cooldown_sec: number;
  line_hysteresis_margin: number;
  evidence_retention_days: number;
  repeated_movement_window_min: number;
  missed_exit_threshold_hours: number;
  operating_hour_start: number;
  operating_hour_end: number;
  diagnostics: SettingsDiagnostics;
}

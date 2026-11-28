from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np


@dataclass
class SyntheticBusMovement:
    plate_text: str
    start_frame: int
    end_frame: int
    start_y: float  # normalized vertical position (0=top OUTSIDE, 1=bottom INSIDE)
    end_y: float
    x_center: float = 0.50
    blur_plate: bool = False
    drop_frames: Tuple[int, int] | None = None  # optional temporary occlusion gap
    jitter_amplitude: float = 0.0


def _draw_synthetic_campus_gate_background(width: int, height: int, line_y: float = 0.55) -> np.ndarray:
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    # Sky/campus trees outside (top) + asphalt road + campus courtyard (bottom)
    frame[:] = (60, 72, 62)
    road_x1 = int(width * 0.22)
    road_x2 = int(width * 0.78)
    cv2.rectangle(frame, (road_x1, 0), (road_x2, height), (72, 75, 82), -1)
    # Road lane borders
    cv2.line(frame, (road_x1, 0), (road_x1, height), (210, 210, 210), 4)
    cv2.line(frame, (road_x2, 0), (road_x2, height), (210, 210, 210), 4)
    # Dashed centerline
    for y in range(10, height, 44):
        cv2.line(frame, (width // 2, y), (width // 2, min(height, y + 22)), (180, 180, 140), 2)

    # Gate pillars
    ly = int(height * line_y)
    cv2.rectangle(frame, (road_x1 - 36, ly - 18), (road_x1, ly + 18), (185, 195, 210), -1)
    cv2.rectangle(frame, (road_x2, ly - 18), (road_x2 + 36, ly + 18), (185, 195, 210), -1)
    cv2.putText(frame, "OUTSIDE CAMPUS", (20, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (220, 230, 240), 2)
    cv2.putText(frame, "INSIDE CAMPUS", (20, height - 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (170, 240, 210), 2)
    return frame


def _draw_yellow_college_bus(
    frame: np.ndarray,
    cx: int,
    cy: int,
    bw: int,
    bh: int,
    plate_text: str,
    blur_plate: bool = False,
) -> None:
    x1 = cx - bw // 2
    y1 = cy - bh
    x2 = cx + bw // 2
    y2 = cy

    # Wheels
    cv2.rectangle(frame, (x1 + 10, y2 - 14), (x1 + 32, y2 + 6), (25, 25, 25), -1)
    cv2.rectangle(frame, (x2 - 32, y2 - 14), (x2 - 10, y2 + 6), (25, 25, 25), -1)

    # Bright college bus yellow body in BGR: (0, 200, 250) -> strong HSV yellow
    cv2.rectangle(frame, (x1, y1), (x2, y2), (18, 205, 252), -1)
    cv2.rectangle(frame, (x1, y1), (x2, y2), (12, 130, 180), 3)

    # Windshield (dark slate)
    ws_x1, ws_y1 = x1 + int(bw * 0.12), y1 + int(bh * 0.14)
    ws_x2, ws_y2 = x2 - int(bw * 0.12), y1 + int(bh * 0.44)
    cv2.rectangle(frame, (ws_x1, ws_y1), (ws_x2, ws_y2), (45, 52, 65), -1)

    # Headlights
    cv2.circle(frame, (x1 + 22, y1 + int(bh * 0.72)), 8, (240, 245, 255), -1)
    cv2.circle(frame, (x2 - 22, y1 + int(bh * 0.72)), 8, (240, 245, 255), -1)

    # High-contrast white license plate in lower bumper
    pw = int(bw * 0.74)
    ph = max(32, int(bh * 0.22))
    px1 = cx - pw // 2
    py1 = y1 + int(bh * 0.68)
    px2 = px1 + pw
    py2 = min(y2 - 6, py1 + ph)

    cv2.rectangle(frame, (px1, py1), (px2, py2), (245, 248, 250), -1)
    cv2.rectangle(frame, (px1, py1), (px2, py2), (40, 40, 40), 2)

    if plate_text:
        font_scale = 0.72 if bw >= 180 else 0.56
        text_size, _ = cv2.getTextSize(plate_text, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 2)
        tx = cx - text_size[0] // 2
        ty = py1 + (py2 - py1 + text_size[1]) // 2 - 2
        cv2.putText(
            frame,
            plate_text,
            (tx, ty),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            (15, 15, 15),
            2,
            cv2.LINE_AA,
        )

    if blur_plate:
        roi = frame[max(0, py1) : max(1, py2), max(0, px1) : max(1, px2)]
        if roi.size > 0:
            blurred = cv2.GaussianBlur(roi, (25, 25), 14)
            frame[max(0, py1) : max(1, py2), max(0, px1) : max(1, px2)] = blurred


def generate_synthetic_gate_video(
    output_path: Path,
    movements: List[SyntheticBusMovement],
    total_frames: int = 120,
    fps: float = 15.0,
    width: int = 800,
    height: int = 500,
    line_y: float = 0.55,
    manifest_path: Optional[Path] = None,
) -> Path:
    """Generate a deterministic MP4 video for testing bus detection, ByteTrack, crossing, and OCR."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(output_path), fourcc, fps, (width, height))
    if not writer.isOpened():
        raise RuntimeError(f"Unable to open OpenCV VideoWriter for '{output_path}'.")

    base_bg = _draw_synthetic_campus_gate_background(width, height, line_y=line_y)

    try:
        for f_idx in range(total_frames):
            frame = base_bg.copy()
            for mv in movements:
                if not (mv.start_frame <= f_idx <= mv.end_frame):
                    continue
                if mv.drop_frames and mv.drop_frames[0] <= f_idx <= mv.drop_frames[1]:
                    continue

                span = max(1, mv.end_frame - mv.start_frame)
                progress = (f_idx - mv.start_frame) / float(span)
                y_norm = mv.start_y + progress * (mv.end_y - mv.start_y)
                if mv.jitter_amplitude > 0:
                    y_norm += mv.jitter_amplitude * float(np.sin(f_idx * 1.3))

                cx = int(mv.x_center * width)
                cy = int(y_norm * height)
                _draw_yellow_college_bus(
                    frame,
                    cx=cx,
                    cy=cy,
                    bw=230,
                    bh=175,
                    plate_text=mv.plate_text,
                    blur_plate=mv.blur_plate,
                )

            cv2.putText(
                frame,
                f"SYNTHETIC FIXTURE | FRAME {f_idx:03d}",
                (width - 310, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (210, 220, 235),
                1,
                cv2.LINE_AA,
            )
            writer.write(frame)
    finally:
        writer.release()

    if manifest_path is not None:
        manifest = {
            "note": "Deterministic synthetic test fixture for validating CV event logic (not real CCTV).",
            "fps": fps,
            "total_frames": total_frames,
            "line_y": line_y,
            "movements": [
                {
                    "plate_text": m.plate_text,
                    "start_frame": m.start_frame,
                    "end_frame": m.end_frame,
                    "start_y": m.start_y,
                    "end_y": m.end_y,
                    "blur_plate": m.blur_plate,
                }
                for m in movements
            ],
        }
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    return output_path

from __future__ import annotations

from pathlib import Path
from typing import List, Protocol

import cv2
import numpy as np

from app.services.tracker import DetectionBox


class ModelWeightsMissingError(RuntimeError):
    """Raised explicitly when YOLO11 weights are required but missing on disk."""


class BusDetector(Protocol):
    mode_label: str

    def detect(self, frame_bgr: np.ndarray) -> List[DetectionBox]:
        ...


class YOLO11BusDetector:
    """Real YOLO11 detector filtering COCO bus class (5) on CPU/GPU."""

    BUS_CLASS_ID = 5

    def __init__(self, weights_path: Path, conf_threshold: float = 0.35) -> None:
        self.weights_path = Path(weights_path)
        if not self.weights_path.exists() or not self.weights_path.is_file():
            raise ModelWeightsMissingError(
                f"YOLO11 weights not found at '{self.weights_path}'. "
                "Download weights via 'python scripts/download_models.py' or choose "
                "'synthetic_fixture' mode for deterministic CPU logic testing."
            )

        from ultralytics import YOLO

        self.model = YOLO(str(self.weights_path))
        self.conf_threshold = conf_threshold
        self.mode_label = "yolo11_bus"

    def detect(self, frame_bgr: np.ndarray) -> List[DetectionBox]:
        results = self.model.predict(
            source=frame_bgr,
            classes=[self.BUS_CLASS_ID],
            conf=self.conf_threshold,
            verbose=False,
        )
        boxes_out: List[DetectionBox] = []
        if not results:
            return boxes_out
        boxes = results[0].boxes
        if boxes is None or len(boxes) == 0:
            return boxes_out

        xyxy_arr = boxes.xyxy.cpu().numpy()
        conf_arr = boxes.conf.cpu().numpy()
        cls_arr = boxes.cls.cpu().numpy()
        for (x1, y1, x2, y2), conf, cls_id in zip(xyxy_arr, conf_arr, cls_arr):
            boxes_out.append(
                DetectionBox(
                    x1=float(x1),
                    y1=float(y1),
                    x2=float(x2),
                    y2=float(y2),
                    conf=float(conf),
                    cls_id=int(cls_id),
                )
            )
        return boxes_out


class FixtureBusDetector:
    """OpenCV color+contour proxy detector for deterministic synthetic campus-bus videos.

    IMPORTANT: This detector segments synthetic yellow college buses in test/demo MP4 clips
    for validating tracking, virtual-line crossing, and event logic without requiring YOLO weights.
    It does NOT claim real-world CCTV bus detection accuracy.
    """

    def __init__(self, min_area_ratio: float = 0.015) -> None:
        self.min_area_ratio = min_area_ratio
        self.mode_label = "synthetic_fixture_opencv"

    def detect(self, frame_bgr: np.ndarray) -> List[DetectionBox]:
        h, w = frame_bgr.shape[:2]
        min_area = h * w * self.min_area_ratio

        hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
        # Yellow/amber college bus body color range in HSV
        lower_yellow = np.array([15, 95, 110], dtype=np.uint8)
        upper_yellow = np.array([36, 255, 255], dtype=np.uint8)
        mask = cv2.inRange(hsv, lower_yellow, upper_yellow)

        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        detections: List[DetectionBox] = []
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < min_area:
                continue
            x, y, bw, bh = cv2.boundingRect(cnt)
            if bw < 45 or bh < 45:
                continue
            aspect = bw / max(bh, 1)
            if not (0.45 <= aspect <= 2.4):
                continue
            fill_ratio = min(1.0, area / float(bw * bh))
            conf = round(0.75 + 0.22 * fill_ratio, 3)
            detections.append(
                DetectionBox(
                    x1=float(x),
                    y1=float(y),
                    x2=float(x + bw),
                    y2=float(y + bh),
                    conf=conf,
                    cls_id=5,
                )
            )
        return detections

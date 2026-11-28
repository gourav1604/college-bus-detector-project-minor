from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Protocol, Tuple

import cv2
import numpy as np

from app.services.plate_utils import is_valid_plate_candidate, normalize_plate


class OCRWeightsMissingError(RuntimeError):
    """Raised when EasyOCR model weights are unavailable locally."""


@dataclass
class OCRReading:
    raw_text: str
    normalized_text: str
    confidence: float
    backend: str


class PlateReader(Protocol):
    def read_plate(self, plate_crop_bgr: np.ndarray) -> OCRReading:
        ...


def compute_sharpness(image_bgr: np.ndarray) -> float:
    if image_bgr is None or image_bgr.size == 0:
        return 0.0
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def extract_plate_roi(frame_bgr: np.ndarray, bbox_xyxy: Tuple[float, float, float, float]) -> np.ndarray:
    """Crop the lower front/rear bumper zone and refine to the brightest rectangular plate region if present."""
    fh, fw = frame_bgr.shape[:2]
    x1, y1, x2, y2 = bbox_xyxy
    bw = max(1.0, x2 - x1)
    bh = max(1.0, y2 - y1)

    rx1 = max(0, int(x1 + bw * 0.14))
    rx2 = min(fw, int(x2 - bw * 0.14))
    ry1 = max(0, int(y1 + bh * 0.56))
    ry2 = min(fh, int(y2 - bh * 0.04))

    if rx2 <= rx1 or ry2 <= ry1:
        rx1, ry1 = max(0, int(x1)), max(0, int(y1))
        rx2, ry2 = min(fw, int(x2)), min(fh, int(y2))

    bumper = frame_bgr[ry1:ry2, rx1:rx2]
    if bumper.size == 0:
        return bumper

    # Try locating a light/white/amber rectangular plate sub-region inside the bumper crop
    hsv = cv2.cvtColor(bumper, cv2.COLOR_BGR2HSV)
    # Bright low-saturation (white plate) OR bright yellow plate with distinct boundary
    white_mask = cv2.inRange(hsv, np.array([0, 0, 175]), np.array([180, 65, 255]))
    contours, _ = cv2.findContours(white_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    bh_c, bw_c = bumper.shape[:2]
    best_rect = None
    best_score = 0.0
    for cnt in contours:
        px, py, pw, ph = cv2.boundingRect(cnt)
        if pw < 36 or ph < 12:
            continue
        aspect = pw / float(max(ph, 1))
        if not (2.2 <= aspect <= 8.0):
            continue
        area = pw * ph
        if area > bw_c * bh_c * 0.85:
            continue
        score = float(area)
        if score > best_score:
            best_score = score
            best_rect = (px, py, pw, ph)

    if best_rect is not None:
        px, py, pw, ph = best_rect
        pad_x = max(2, int(pw * 0.04))
        pad_y = max(2, int(ph * 0.08))
        cx1 = max(0, px - pad_x)
        cy1 = max(0, py - pad_y)
        cx2 = min(bw_c, px + pw + pad_x)
        cy2 = min(bh_c, py + ph + pad_y)
        refined = bumper[cy1:cy2, cx1:cx2]
        if refined.size > 0:
            return refined

    return bumper


def preprocess_plate_for_ocr(plate_bgr: np.ndarray) -> np.ndarray:
    """Enhance plate contrast and upscale slightly for OCR accuracy."""
    if plate_bgr is None or plate_bgr.size == 0:
        return plate_bgr
    gray = cv2.cvtColor(plate_bgr, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape[:2]
    if h < 48:
        scale = max(2.0, 64.0 / max(h, 1))
        gray = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    return cv2.bilateralFilter(enhanced, 5, 50, 50)


class EasyOCRPlateReader:
    """EasyOCR license-plate reader with explicit offline/missing-weights guard."""

    _ALLOWLIST = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789- "

    def __init__(self, model_storage_dir: Optional[Path] = None, allow_download: bool = False) -> None:
        import easyocr

        storage = Path(model_storage_dir) if model_storage_dir else Path.home() / ".EasyOCR" / "model"
        if not allow_download:
            has_models = storage.exists() and any(storage.glob("*.pth"))
            if not has_models:
                raise OCRWeightsMissingError(
                    f"EasyOCR model files not found in '{storage}'. "
                    "Run 'python scripts/download_models.py --with-ocr' to cache OCR weights locally."
                )

        self._reader = easyocr.Reader(
            ["en"],
            gpu=False,
            model_storage_directory=str(storage),
            download_enabled=allow_download,
            verbose=False,
        )

    def read_plate(self, plate_crop_bgr: np.ndarray) -> OCRReading:
        if plate_crop_bgr is None or plate_crop_bgr.size == 0:
            return OCRReading("", "", 0.0, "easyocr")

        prep = preprocess_plate_for_ocr(plate_crop_bgr)
        results = self._reader.readtext(prep, detail=1, allowlist=self._ALLOWLIST, paragraph=False)
        if not results:
            return OCRReading("", "", 0.0, "easyocr")

        # Sort fragments left-to-right and join
        results_sorted = sorted(results, key=lambda r: min(pt[0] for pt in r[0]))
        fragments: List[str] = []
        confs: List[float] = []
        for _bbox, text, conf in results_sorted:
            cleaned = text.strip().upper()
            if cleaned:
                fragments.append(cleaned)
                confs.append(float(conf))

        raw_text = " ".join(fragments).strip()
        norm_text = normalize_plate(raw_text)
        avg_conf = sum(confs) / len(confs) if confs else 0.0
        if not is_valid_plate_candidate(norm_text):
            avg_conf *= 0.45

        return OCRReading(
            raw_text=raw_text,
            normalized_text=norm_text,
            confidence=round(float(avg_conf), 3),
            backend="easyocr",
        )


class FixtureTemplatePlateReader:
    """Pure-OpenCV character-template OCR reader for synthetic fixture MP4 plates.

    Reads dark characters from rendered high-contrast license plates in synthetic videos
    without external model downloads. Used strictly for deterministic CPU fixture validation.
    """

    _CHARSET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    _TEMPLATE_W = 28
    _TEMPLATE_H = 40

    def __init__(self) -> None:
        self._templates: Dict[str, np.ndarray] = self._build_templates()

    @classmethod
    def _normalize_glyph(cls, binary_glyph: np.ndarray) -> np.ndarray:
        """Center a binary foreground glyph (white on black) into a fixed canvas preserving aspect."""
        gh, gw = binary_glyph.shape[:2]
        inner_w = cls._TEMPLATE_W - 6
        inner_h = cls._TEMPLATE_H - 6
        scale = min(inner_w / max(gw, 1), inner_h / max(gh, 1))
        nw = max(1, int(round(gw * scale)))
        nh = max(1, int(round(gh * scale)))
        resized = cv2.resize(binary_glyph, (nw, nh), interpolation=cv2.INTER_AREA)
        _, resized = cv2.threshold(resized, 110, 255, cv2.THRESH_BINARY)

        canvas = np.zeros((cls._TEMPLATE_H, cls._TEMPLATE_W), dtype=np.uint8)
        ox = (cls._TEMPLATE_W - nw) // 2
        oy = (cls._TEMPLATE_H - nh) // 2
        canvas[oy : oy + nh, ox : ox + nw] = resized
        return canvas

    def _build_templates(self) -> Dict[str, np.ndarray]:
        templates: Dict[str, np.ndarray] = {}
        for ch in self._CHARSET:
            canvas = np.full((64, 56), 255, dtype=np.uint8)
            cv2.putText(
                canvas,
                ch,
                (10, 46),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.95,
                0,
                2,
                cv2.LINE_AA,
            )
            ys, xs = np.where(canvas < 128)
            if len(xs) == 0 or len(ys) == 0:
                continue
            glyph = canvas[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
            _, binary = cv2.threshold(glyph, 140, 255, cv2.THRESH_BINARY_INV)
            templates[ch] = self._normalize_glyph(binary)
        return templates

    def read_plate(self, plate_crop_bgr: np.ndarray) -> OCRReading:
        if plate_crop_bgr is None or plate_crop_bgr.size == 0:
            return OCRReading("", "", 0.0, "fixture_template_ocr")

        # Reject heavily blurred crops honestly using Laplacian sharpness check
        sharpness = compute_sharpness(plate_crop_bgr)
        if sharpness < 18.0:
            return OCRReading("", "", 0.12, "fixture_template_ocr")

        gray = cv2.cvtColor(plate_crop_bgr, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape[:2]
        if h < 44:
            scale = max(2.0, 56.0 / max(h, 1))
            gray = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)

        _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        num_labels, _labels, stats, _centroids = cv2.connectedComponentsWithStats(thresh, connectivity=8)

        gh, gw = gray.shape[:2]
        char_boxes: List[Tuple[int, int, int, int]] = []
        for idx in range(1, num_labels):
            x, y, cw, ch, area = stats[idx]
            if ch < gh * 0.25 or ch > gh * 0.90:
                continue
            if cw < 3 or cw > gw * 0.25:
                continue
            if area < 15:
                continue
            char_boxes.append((int(x), int(y), int(cw), int(ch)))

        if len(char_boxes) < 4:
            return OCRReading("", "", 0.2, "fixture_template_ocr")

        char_boxes.sort(key=lambda b: b[0])
        chars: List[str] = []
        scores: List[float] = []
        prev_right: Optional[int] = None
        raw_parts: List[str] = []

        median_h = float(np.median([b[3] for b in char_boxes]))
        for x, y, cw, ch in char_boxes:
            glyph = thresh[y : y + ch, x : x + cw]
            norm_glyph = self._normalize_glyph(glyph)

            best_ch = "?"
            best_score = -1.0
            glyph_fg = norm_glyph > 127
            for candidate_ch, tmpl in self._templates.items():
                corr = float(cv2.matchTemplate(norm_glyph, tmpl, cv2.TM_CCOEFF_NORMED)[0, 0])
                tmpl_fg = tmpl > 127
                union = float(np.logical_or(glyph_fg, tmpl_fg).sum())
                iou = float(np.logical_and(glyph_fg, tmpl_fg).sum()) / union if union > 0 else 0.0
                score = 0.65 * corr + 0.35 * iou
                if score > best_score:
                    best_score = score
                    best_ch = candidate_ch

            if best_score < 0.35:
                continue

            if prev_right is not None and (x - prev_right) > median_h * 0.35:
                raw_parts.append(" ")
            raw_parts.append(best_ch)
            chars.append(best_ch)
            scores.append(max(0.0, min(1.0, best_score)))
            prev_right = x + cw

        raw_text = "".join(raw_parts).strip()
        norm_text = normalize_plate("".join(chars))
        avg_conf = (sum(scores) / len(scores)) if scores else 0.0
        if not is_valid_plate_candidate(norm_text):
            avg_conf *= 0.4

        return OCRReading(
            raw_text=raw_text,
            normalized_text=norm_text,
            confidence=round(float(avg_conf), 3),
            backend="fixture_template_ocr",
        )

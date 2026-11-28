"""Download YOLO11n bus-detection weights (and optionally warm EasyOCR English models).

Usage:
    python scripts/download_models.py
    python scripts/download_models.py --with-ocr
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
MODELS_DIR = BACKEND_DIR / "models"


def download_yolo11n() -> Path:
    from ultralytics import YOLO

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    target = MODELS_DIR / "yolo11n.pt"
    if target.exists():
        print(f"YOLO11 weights already present at: {target}")
        return target

    print("Downloading yolo11n.pt via Ultralytics...")
    model = YOLO("yolo11n.pt")
    ckpt_path = Path(model.ckpt_path) if getattr(model, "ckpt_path", None) else Path("yolo11n.pt")
    if ckpt_path.exists() and ckpt_path.resolve() != target.resolve():
        shutil.copy2(ckpt_path, target)
    print(f"Saved YOLO11 weights to: {target}")
    return target


def download_easyocr() -> None:
    import easyocr

    storage = Path.home() / ".EasyOCR" / "model"
    storage.mkdir(parents=True, exist_ok=True)
    print(f"Warming EasyOCR English models into: {storage} ...")
    easyocr.Reader(["en"], gpu=False, model_storage_directory=str(storage), download_enabled=True)
    print("EasyOCR models cached successfully.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Download CV model weights for Campus Bus Monitoring.")
    parser.add_argument("--with-ocr", action="store_true", help="Also download EasyOCR English detection/recognition weights.")
    args = parser.parse_args()

    try:
        download_yolo11n()
        if args.with_ocr:
            download_easyocr()
    except Exception as exc:
        print(f"Model download failed: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

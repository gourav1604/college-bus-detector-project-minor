"""Generate deterministic synthetic campus gate MP4 demo videos for CPU testing and demonstration.

Usage:
    python scripts/generate_demo_videos.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.services.fixture_generator import SyntheticBusMovement, generate_synthetic_gate_video


def main() -> None:
    samples_dir = BACKEND_DIR / "data" / "samples"
    samples_dir.mkdir(parents=True, exist_ok=True)

    demo_clip = samples_dir / "campus_gate_demo.mp4"
    manifest = samples_dir / "campus_gate_demo.manifest.json"
    generate_synthetic_gate_video(
        output_path=demo_clip,
        manifest_path=manifest,
        total_frames=200,
        fps=15.0,
        movements=[
            SyntheticBusMovement("MP04 AB 1234", start_frame=6, end_frame=44, start_y=0.22, end_y=0.88, x_center=0.46),
            SyntheticBusMovement("MP04 CB 2468", start_frame=80, end_frame=118, start_y=0.88, end_y=0.22, x_center=0.56),
            SyntheticBusMovement("MP04 ZZ 9999", start_frame=154, end_frame=192, start_y=0.22, end_y=0.88, x_center=0.46, blur_plate=True),
        ],
    )
    print(f"Generated deterministic synthetic demo video: {demo_clip}")
    print(f"Generated manifest: {manifest}")


if __name__ == "__main__":
    main()

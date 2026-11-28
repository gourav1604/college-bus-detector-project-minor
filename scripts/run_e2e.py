"""Run Playwright E2E test with deterministic server startup and clean Windows/Linux process-tree teardown."""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
FRONTEND_DIR = ROOT / "frontend"


def _wait_ready(url: str, timeout: float = 25.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status < 500:
                    return
        except Exception:
            time.sleep(0.3)
    raise TimeoutError(f"Server did not become ready at {url} within {timeout}s")


def _kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=3)


def main() -> int:
    for p in (BACKEND_DIR / "data").glob("e2e_test.db*"):
        p.unlink(missing_ok=True)

    py_exe = BACKEND_DIR / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not py_exe.exists():
        py_exe = Path(sys.executable)

    backend_env = os.environ.copy()
    backend_env["APP_ENV"] = "test"
    backend_env["DATABASE_URL"] = "sqlite:///./data/e2e_test.db"

    backend_proc = subprocess.Popen(
        [str(py_exe), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(BACKEND_DIR),
        env=backend_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    frontend_proc = subprocess.Popen(
        ["node", "./node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", "5173"],
        cwd=str(FRONTEND_DIR),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        _wait_ready("http://127.0.0.1:8000/api/health")
        _wait_ready("http://127.0.0.1:5173")

        pw_env = os.environ.copy()
        pw_env["PW_EXTERNAL_SERVERS"] = "1"
        npx_cmd = "npx.cmd" if os.name == "nt" else "npx"
        res = subprocess.run(
            [npx_cmd, "playwright", "test", "--reporter=line"],
            cwd=str(FRONTEND_DIR),
            env=pw_env,
            check=False,
        )
        return res.returncode
    finally:
        _kill_tree(frontend_proc)
        _kill_tree(backend_proc)


if __name__ == "__main__":
    sys.exit(main())

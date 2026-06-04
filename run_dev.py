#!/usr/bin/env python3
"""Start backend + frontend together. Ctrl+C stops both.

Backend (Flask debug=True) auto-reloads when .py files change.
Frontend serves static files — no restart needed; refresh the browser (no-cache enabled for .html/.js).
"""

import os
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
procs = []


def shutdown(*_):
    print("\nStopping servers…")
    for p in procs:
        try:
            p.terminate()
        except OSError:
            pass
    for p in procs:
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            p.kill()
    sys.exit(0)


def main():
    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    python = os.path.join(ROOT, ".venv", "bin", "python")
    if not os.path.isfile(python):
        python = sys.executable

    print("Starting backend  → http://localhost:8001  (auto-reloads on .py changes)")
    print("Starting frontend → http://localhost:5500/interview_practice.html")
    print("Press Ctrl+C to stop both\n")

    procs.append(
        subprocess.Popen(
            [python, "backend.py"],
            cwd=ROOT,
        )
    )
    procs.append(
        subprocess.Popen(
            [python, "serve_frontend.py"],
            cwd=ROOT,
        )
    )

    for p in procs:
        p.wait()


if __name__ == "__main__":
    main()

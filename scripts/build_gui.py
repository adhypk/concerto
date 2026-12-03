#!/usr/bin/env python3
"""Build Concerto's Tauri desktop app as a single installer or portable folder."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    arguments = sys.argv[1:]
    if "--legacy-pyside" in arguments:
        arguments.remove("--legacy-pyside")
        script = ROOT / "scripts" / "build_gui_legacy.py"
    else:
        script = ROOT / "scripts" / "package_tauri.py"
    return subprocess.run([sys.executable, str(script), *arguments], cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())

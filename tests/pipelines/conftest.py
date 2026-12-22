"""Pytest configuration for pipeline unit tests.

Ensures ``data/`` is importable so that ``from process.reporting import ...``
resolves correctly when tests are run from any working directory.
"""

from __future__ import annotations

import sys
from pathlib import Path

_THIS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _THIS_DIR.parents[1]  # Nexova-website/
_DATA_DIR = _REPO_ROOT / "data"

if str(_DATA_DIR) not in sys.path:
    sys.path.insert(0, str(_DATA_DIR))

"""Shared fixtures for the edge-module (src/) test suite.

These tests exercise the Raspberry Pi edge components in SIMULATE mode only —
no hardware, no network, no live backend. We put ``src/`` on the import path so
the modules import as top-level packages (``llm_router``, ``bell_player``, …),
matching how they run on the Pi (``PYTHONPATH=src``).
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

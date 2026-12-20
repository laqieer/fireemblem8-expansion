"""Host-only safe wrapper exposing Ch5x slot-5 isolation native tests to host-tests discovery."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.modernize.tests.test_ch5x_isolation_native import Ch5xIsolationNativeTests  # noqa: E402,F401

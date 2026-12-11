"""Make the repository root importable and install the pytest shim if needed."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests import _pytest_shim  # noqa: E402

_pytest_shim.install()

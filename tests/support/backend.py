"""Makes the backend importable: `from tests.support import backend` before `import burnglass`."""

import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[2] / "package" / "contents" / "code"
sys.path.insert(0, str(CODE))

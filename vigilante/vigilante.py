"""The director's watcher. Run it with Python 3.14; only the standard library and `gh api` GET.

uv run --no-project --python 3.14 --quiet vigilante/vigilante.py [--una-vez | --resumen]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from vigil.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())

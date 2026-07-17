"""Resource resolution that works both from source and from a frozen executable.

When packaged with PyInstaller, bundled data files are unpacked to a temporary
directory exposed as ``sys._MEIPASS``. When running from source, data lives at
the project root. This helper hides that difference so ``engine_service`` can
ask for ``data/rules.json`` regardless of how the app is launched.
"""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    return getattr(sys, "frozen", False)


def _candidate_roots() -> list[Path]:
    roots: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass))
    # Directory of the executable (one-dir builds keep data alongside it).
    if is_frozen():
        roots.append(Path(sys.executable).resolve().parent)
    # Project root when running from source: src/traceable_copilot/resources.py
    roots.append(Path(__file__).resolve().parents[2])
    # Current working directory as a last resort.
    roots.append(Path.cwd())
    return roots


def resource_path(relative: str) -> str:
    """Return the first existing absolute path for ``relative`` across known roots."""
    rel = Path(relative)
    if rel.is_absolute() and rel.exists():
        return str(rel)
    for root in _candidate_roots():
        candidate = root / rel
        if candidate.exists():
            return str(candidate)
    # Fall back to the project-root join so callers get a clear missing-file error.
    return str(_candidate_roots()[-2] / rel)

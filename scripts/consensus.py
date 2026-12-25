"""Compatibility entry point for the local consensus workbench."""

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from apps.consensus.__main__ import main
from apps.consensus.workspace import Workspace

__all__ = ["Workspace", "main"]

if __name__ == "__main__":
    main()

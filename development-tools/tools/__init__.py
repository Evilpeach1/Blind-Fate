"""The caller selects the kernel checkout. Tool assets always belong to the development-tools directory."""

from pathlib import Path

ROOT = Path.cwd().resolve()
TOOL_ROOT = Path(__file__).resolve().parents[1]

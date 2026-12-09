"""Project settings loader."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_settings(path: str | Path = "config/settings.yaml") -> dict[str, Any]:
    """Load YAML settings; relative paths are resolved from the project root."""
    p = Path(path)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    with p.open(encoding="utf-8") as f:
        settings = yaml.safe_load(f)
    if settings.get("mode") not in settings.get("n_users", {}):
        raise ValueError(f"Unknown mode {settings.get('mode')!r}; expected one of n_users keys")
    return settings


def project_path(rel: str | Path) -> Path:
    return PROJECT_ROOT / rel

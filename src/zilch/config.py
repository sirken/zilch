"""Persistent JSON settings for Zilch."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def data_dir() -> Path:
    """Platform-appropriate user data directory."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home()))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    d = base / "zilch"
    d.mkdir(parents=True, exist_ok=True)
    return d


DEFAULTS: dict = {
    "min_entry_enabled": True,   # need 1,000 in one turn to get on the board
    "rounds": 10,
    "player_name": "",
}

MIN_ENTRY_POINTS = 1000
MIN_ROUNDS, MAX_ROUNDS = 1, 100


def _config_path() -> Path:
    return data_dir() / "config.json"


def load() -> dict:
    path = _config_path()
    if path.exists():
        try:
            return {**DEFAULTS, **json.loads(path.read_text())}
        except Exception:
            pass
    return dict(DEFAULTS)


def save(cfg: dict) -> None:
    _config_path().write_text(json.dumps(cfg, indent=2))


def min_entry(cfg: dict) -> int:
    return MIN_ENTRY_POINTS if cfg.get("min_entry_enabled", True) else 0


def rounds(cfg: dict) -> int:
    try:
        n = int(cfg.get("rounds", 10))
    except (TypeError, ValueError):
        n = 10
    return max(MIN_ROUNDS, min(MAX_ROUNDS, n))

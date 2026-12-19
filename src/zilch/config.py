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
    "auto_select_all_valid": True,  # hold every rolled die when they all score together
    "auto_select_single": True,    # hold the dice when a roll has only one scoring choice
    "auto_select_triples": True,   # hold any number rolled 3+ times, even with other dice
    "auto_select_ones_fives": "none",  # "all", "single" (one 1, else one 5) or "none"
    "auto_roll_new_game": True,    # roll automatically when a new game starts
    "auto_roll_after_bank": True,  # next turn rolls automatically after banking
    # Single player: need 1,000 in one turn to get on the board. (Multiplayer
    # games choose this in the new-game dialog, on by default.)
    "single_min_entry": False,
    "end_mode": "rounds",        # "rounds" or "points"
    "rounds": 10,
    "target_points": 10000,
    "player_name": "",
}

MIN_ENTRY_POINTS = 1000
MIN_ROUNDS, MAX_ROUNDS = 1, 100
MIN_TARGET, MAX_TARGET, TARGET_STEP = 1000, 100000, 500


def _config_path() -> Path:
    return data_dir() / "config.json"


def load() -> dict:
    path = _config_path()
    if path.exists():
        try:
            cfg = {**DEFAULTS, **json.loads(path.read_text())}
            cfg.pop("min_entry_enabled", None)  # replaced by single_min_entry
            return cfg
        except Exception:
            pass
    return dict(DEFAULTS)


def save(cfg: dict) -> None:
    _config_path().write_text(json.dumps(cfg, indent=2))


def min_entry(enabled: bool) -> int:
    return MIN_ENTRY_POINTS if enabled else 0


def single_min_entry(cfg: dict) -> bool:
    return bool(cfg.get("single_min_entry", False))


def end_mode(cfg: dict) -> str:
    return "points" if cfg.get("end_mode") == "points" else "rounds"


def target_points(cfg: dict) -> int:
    try:
        n = int(cfg.get("target_points", 10000))
    except (TypeError, ValueError):
        n = 10000
    return max(MIN_TARGET, min(MAX_TARGET, n))


def game_kwargs(cfg: dict, min_entry_on: bool) -> dict:
    """Keyword arguments for ZilchGame from the saved settings."""
    return {
        "rounds": rounds(cfg),
        "min_entry": min_entry(min_entry_on),
        "end_mode": end_mode(cfg),
        "target": target_points(cfg),
    }


def ones_fives_mode(cfg: dict) -> str:
    """How to pre-select 1s and 5s after a roll: "all", "single" or "none"."""
    value = cfg.get("auto_select_ones_fives", "none")
    if value is True:      # earlier on/off checkbox
        return "all"
    return value if value in ("all", "single", "none") else "none"


def game_type(cfg: dict) -> tuple[str, int]:
    """(end_mode, rounds-or-target) for the configured game, as used by db leaderboards."""
    if end_mode(cfg) == "points":
        return ("points", target_points(cfg))
    return ("rounds", rounds(cfg))


def rounds(cfg: dict) -> int:
    try:
        n = int(cfg.get("rounds", 10))
    except (TypeError, ValueError):
        n = 10
    return max(MIN_ROUNDS, min(MAX_ROUNDS, n))

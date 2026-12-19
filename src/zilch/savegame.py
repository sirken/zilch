"""Persist an in-progress game so quitting and reopening resumes it."""

from __future__ import annotations

import json
import os
from pathlib import Path

from .config import data_dir
from .game import ZilchGame

SAVE_VERSION = 1


def _path() -> Path:
    return data_dir() / "savegame.json"


def save(game: ZilchGame, solo_unnamed: bool = False,
         commentary: list | None = None) -> None:
    """Write the game (and its commentary lines) atomically (temp file + rename)."""
    payload = {
        "version": SAVE_VERSION,
        "solo_unnamed": solo_unnamed,
        "game": game.to_dict(),
        "commentary": commentary or [],
    }
    path = _path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload))
    os.replace(tmp, path)


def load() -> tuple[ZilchGame, bool] | None:
    """(game, solo_unnamed) for an unfinished saved game, else None."""
    path = _path()
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text())
        if payload.get("version") != SAVE_VERSION:
            raise ValueError("unknown save version")
        game = ZilchGame.from_dict(payload["game"])
    except Exception:
        clear()  # unreadable or from an incompatible version: start fresh
        return None
    if game.is_over:
        clear()
        return None
    return game, bool(payload.get("solo_unnamed", False))


def load_commentary() -> list:
    """Commentary lines saved with the game (commentary.Line objects)."""
    from .commentary import Commentator
    try:
        payload = json.loads(_path().read_text())
    except (OSError, ValueError):
        return []
    return Commentator.lines_from_list(payload.get("commentary", []))


def clear() -> None:
    try:
        _path().unlink()
    except FileNotFoundError:
        pass

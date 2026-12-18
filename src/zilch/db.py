"""SQLite persistence for finished games and stats."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

from .config import data_dir

DB_PATH: Path | None = None  # resolved lazily so tests can override

# Columns shown in the stats tables, in display order: (key, header, numeric).
RESULT_COLUMNS: list[tuple[str, str, bool]] = [
    ("played_at", "Date", False),
    ("name", "Player", False),
    ("score", "Score", True),
    ("result", "Result", False),
    ("mode", "Mode", False),
    ("rounds", "Rounds", True),
    ("best_turn", "Best Turn", True),
    ("zilches", "Zilches", True),
]
TOP_COLUMNS: list[tuple[str, str, bool]] = [
    ("rank", "#", True),
    ("name", "Player", False),
    ("score", "Score", True),
    ("mode", "Mode", False),
    ("rounds", "Rounds", True),
    ("played_at", "Date", False),
]


def _path(db_path: Path | None) -> Path:
    return db_path or DB_PATH or (data_dir() / "zilch.db")


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(_path(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: Path | None = None) -> None:
    with _connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS games (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                played_at   TEXT    NOT NULL,
                mode        TEXT    NOT NULL,
                rounds      INTEGER NOT NULL,
                num_players INTEGER NOT NULL,
                min_entry   INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS results (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id   INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE,
                name      TEXT    NOT NULL,
                score     INTEGER NOT NULL,
                result    TEXT    NOT NULL,
                best_turn INTEGER NOT NULL DEFAULT 0,
                zilches   INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_results_score ON results(score DESC);
            """
        )


def record_game(
    mode: str,
    rounds: int,
    min_entry: int,
    players: list[dict],
    db_path: Path | None = None,
) -> int:
    """Store a finished game.

    ``players`` items need keys: name, score, result, best_turn, zilches.
    """
    played_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO games (played_at, mode, rounds, num_players, min_entry) "
            "VALUES (?, ?, ?, ?, ?)",
            (played_at, mode, rounds, len(players), min_entry),
        )
        game_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO results (game_id, name, score, result, best_turn, zilches) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [
                (game_id, p["name"], p["score"], p["result"],
                 p.get("best_turn", 0), p.get("zilches", 0))
                for p in players
            ],
        )
        return game_id


_SELECT = (
    "SELECT g.played_at, r.name, r.score, r.result, g.mode, g.rounds, "
    "r.best_turn, r.zilches FROM results r JOIN games g ON g.id = r.game_id "
)


def top_scores(limit: int = 5, db_path: Path | None = None) -> list[dict]:
    with _connect(db_path) as conn:
        rows = conn.execute(
            _SELECT + "ORDER BY r.score DESC, g.played_at ASC LIMIT ?", (limit,)
        ).fetchall()
    return [{"rank": i + 1, **dict(r)} for i, r in enumerate(rows)]


def all_results(db_path: Path | None = None) -> list[dict]:
    """Every player's result from every game, newest first."""
    with _connect(db_path) as conn:
        rows = conn.execute(
            _SELECT + "ORDER BY g.played_at DESC, g.id DESC, r.score DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def clear_stats(db_path: Path | None = None) -> None:
    with _connect(db_path) as conn:
        conn.execute("DELETE FROM results")
        conn.execute("DELETE FROM games")


def row_matches(row: dict, columns: list[tuple[str, str, bool]], needle: str) -> bool:
    """Case-insensitive substring filter across every displayed column."""
    if not needle:
        return True
    needle = needle.lower()
    return any(needle in str(row.get(key, "")).lower() for key, _, _ in columns)

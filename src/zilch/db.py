"""SQLite persistence for finished games and stats."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from .config import data_dir

DB_PATH: Path | None = None  # resolved lazily so tests can override

# Columns shown in the stats tables, in display order: (key, header, numeric).
RESULT_COLUMNS: list[tuple[str, str, bool]] = [
    ("played_at", "Date", False),
    ("name", "Player", False),
    ("score", "Score", True),
    ("result", "Result", False),
    ("mode", "Mode", False),
    ("goal", "Goal", False),
    ("rounds", "Rounds", True),
    ("best_turn", "Best Turn", True),
    ("zilches", "Zilches", True),
]
TOP_COLUMNS: list[tuple[str, str, bool]] = [
    ("rank", "#", True),
    ("name", "Player", False),
    ("score", "Score", True),
    ("rounds", "Rounds", True),
    ("mode", "Mode", False),
    ("played_at", "Date", False),
]
TURN_COLUMNS: list[tuple[str, str, bool]] = [
    ("rank", "#", True),
    ("name", "Player", False),
    ("best_turn", "Turn Score", True),
    ("goal", "Game", False),
    ("played_at", "Date", False),
]

# A game type is (end_mode, value): ("rounds", 10) or ("points", 10000).
GameType = tuple[str, int]


def goal_label(end_mode: str, value: int) -> str:
    return f"{value:,} pts" if end_mode == "points" else f"{value} rounds"


def leaderboard_label(game_type: GameType) -> str:
    end_mode, value = game_type
    if end_mode == "points":
        return f"First to {value:,} (fewest rounds)"
    return f"{value} rounds (highest score)"


def _path(db_path: Path | None) -> Path:
    return db_path or DB_PATH or (data_dir() / "zilch.db")


@contextmanager
def _connect(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Connection that commits on success, rolls back on error, and always closes."""
    conn = sqlite3.connect(_path(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    with _connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS games (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                played_at   TEXT    NOT NULL,
                mode        TEXT    NOT NULL,
                goal        TEXT    NOT NULL DEFAULT '',
                rounds      INTEGER NOT NULL,  -- rounds actually played
                num_players INTEGER NOT NULL,
                min_entry   INTEGER NOT NULL,
                end_mode    TEXT    NOT NULL DEFAULT 'rounds',
                target      INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS results (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id   INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE,
                name      TEXT    NOT NULL,
                score     INTEGER NOT NULL,
                result    TEXT    NOT NULL,
                best_turn INTEGER NOT NULL DEFAULT 0,
                zilches   INTEGER NOT NULL DEFAULT 0,
                turns     TEXT    NOT NULL DEFAULT ''  -- JSON list of per-turn points
            );
            CREATE INDEX IF NOT EXISTS idx_results_score ON results(score DESC);
            """
        )
        # Migrate databases created before the "goal" column existed (v0.1.0 dev).
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(games)")}
        if "goal" not in cols:
            conn.execute("ALTER TABLE games ADD COLUMN goal TEXT NOT NULL DEFAULT ''")
            conn.execute("UPDATE games SET goal = rounds || ' rounds'")
        rcols = {r["name"] for r in conn.execute("PRAGMA table_info(results)")}
        if "turns" not in rcols:
            conn.execute("ALTER TABLE results ADD COLUMN turns TEXT NOT NULL DEFAULT ''")
        if "end_mode" not in cols:
            conn.execute(
                "ALTER TABLE games ADD COLUMN end_mode TEXT NOT NULL DEFAULT 'rounds'"
            )
            conn.execute("ALTER TABLE games ADD COLUMN target INTEGER NOT NULL DEFAULT 0")
            conn.execute(
                "UPDATE games SET end_mode = 'points', "
                "target = CAST(REPLACE(REPLACE(goal, ' pts', ''), ',', '') AS INTEGER) "
                "WHERE goal LIKE '% pts'"
            )


def record_game(
    mode: str,
    rounds: int,
    min_entry: int,
    players: list[dict],
    db_path: Path | None = None,
    goal: str = "",
    end_mode: str = "rounds",
    target: int = 0,
) -> int:
    """Store a finished game. ``rounds`` is the number of rounds played;
    ``end_mode``/``target`` say how it ended ("rounds", or "points" at ``target``).

    ``players`` items need keys: name, score, result, best_turn, zilches.
    """
    played_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO games (played_at, mode, goal, rounds, num_players, min_entry, "
            "end_mode, target) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                played_at, mode,
                goal or goal_label(end_mode, target if end_mode == "points" else rounds),
                rounds, len(players), min_entry, end_mode, target,
            ),
        )
        game_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO results (game_id, name, score, result, best_turn, zilches, turns) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (game_id, p["name"], p["score"], p["result"],
                 p.get("best_turn", 0), p.get("zilches", 0),
                 json.dumps(p["turns"]) if p.get("turns") is not None else "")
                for p in players
            ],
        )
        return game_id


_SELECT = (
    "SELECT g.played_at, r.name, r.score, r.result, g.mode, g.goal, g.rounds, "
    "r.best_turn, r.zilches, r.turns FROM results r JOIN games g ON g.id = r.game_id "
)


def _ranked(rows) -> list[dict]:
    return [{"rank": i + 1, **dict(r)} for i, r in enumerate(rows)]


def game_types(db_path: Path | None = None) -> list[GameType]:
    """Every kind of game that has been played, rounds games first."""
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT DISTINCT end_mode, "
            "CASE end_mode WHEN 'points' THEN target ELSE rounds END AS value "
            "FROM games ORDER BY end_mode DESC, value"
        ).fetchall()
    return [(r["end_mode"], r["value"]) for r in rows]


def leaderboard(game_type: GameType, limit: int = 5, db_path: Path | None = None) -> list[dict]:
    """Top results for one kind of game.

    Rounds games rank by highest score. Points games rank by fewest rounds to
    reach the target (ties: higher score); players who fell short aren't ranked.
    """
    end_mode, value = game_type
    with _connect(db_path) as conn:
        if end_mode == "points":
            rows = conn.execute(
                _SELECT + "WHERE g.end_mode = 'points' AND g.target = ? AND r.score >= g.target "
                "ORDER BY g.rounds ASC, r.score DESC, g.played_at ASC LIMIT ?",
                (value, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                _SELECT + "WHERE g.end_mode = 'rounds' AND g.rounds = ? "
                "ORDER BY r.score DESC, g.played_at ASC LIMIT ?",
                (value, limit),
            ).fetchall()
    return _ranked(rows)


def best_result(game_type: GameType, db_path: Path | None = None) -> dict | None:
    """The #1 leaderboard entry for a game type, with ``turns`` decoded
    (an empty list when the game predates per-turn records)."""
    rows = leaderboard(game_type, limit=1, db_path=db_path)
    if not rows:
        return None
    best = rows[0]
    try:
        best["turns"] = json.loads(best["turns"]) if best.get("turns") else []
    except ValueError:
        best["turns"] = []
    return best


def beats(best: dict | None, game_type: GameType, score: int, rounds: int) -> bool:
    """True if a finished result beats ``best`` (the previous #1). Needs a
    previous result: the first game of a type has nothing to beat."""
    if best is None:
        return False
    end_mode, value = game_type
    if end_mode == "points":
        if score < value:
            return False
        return (rounds, -score) < (best["rounds"], -best["score"])
    return score > best["score"]


def top_turns(limit: int = 5, db_path: Path | None = None) -> list[dict]:
    """Highest single-turn scores across all games (one entry per player per game)."""
    with _connect(db_path) as conn:
        rows = conn.execute(
            _SELECT + "WHERE r.best_turn > 0 ORDER BY r.best_turn DESC, g.played_at ASC LIMIT ?",
            (limit,),
        ).fetchall()
    return _ranked(rows)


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

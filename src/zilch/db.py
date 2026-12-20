"""SQLite persistence for finished games and stats."""

from __future__ import annotations

import json
import re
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
    ("date", "Date", False),
]
TURN_COLUMNS: list[tuple[str, str, bool]] = [
    ("rank", "#", True),
    ("name", "Player", False),
    ("best_turn", "Turn", True),
    ("goal", "Game", False),
    ("date", "Date", False),
]
PLAYER_COLUMNS: list[tuple[str, str, bool]] = [
    ("name", "Player", False),
    ("played", "Played", True),
    ("won", "Won", True),
    ("win_pct", "Win %", True),
    ("abandoned", "Abandoned", True),
    ("high_score", "High Score", True),
    ("best_turn", "Best Turn", True),
    ("avg_score", "Average", True),
    ("total_points", "Total", True),
    ("zilches", "Zilches", True),
    ("skunked", "Skunked", True),
    ("last_played", "Last Played", False),
]
NO_VALUE = -1  # numeric stat that doesn't apply (shown as a dash, sorts lowest)


def cell_text(key: str, value) -> str:
    """How a stats value is displayed."""
    if value is None or value == NO_VALUE:
        return "–"
    if key == "win_pct":
        return f"{value}%"
    if isinstance(value, int) and key not in ("rank", "rounds"):
        return f"{value:,}"
    return str(value)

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
                target      INTEGER NOT NULL DEFAULT 0,
                status      TEXT    NOT NULL DEFAULT 'finished'  -- or 'abandoned'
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
        # The pool of player names offered when setting up a multiplayer game.
        new_pool = not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'players'"
        ).fetchone()
        conn.execute(
            "CREATE TABLE IF NOT EXISTS players ("
            " name TEXT PRIMARY KEY COLLATE NOCASE,"
            " last_used TEXT NOT NULL DEFAULT '')"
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
        if "status" not in cols:
            conn.execute(
                "ALTER TABLE games ADD COLUMN status TEXT NOT NULL DEFAULT 'finished'"
            )
        if new_pool:  # seed from everyone who has played before
            seen = conn.execute(
                "SELECT r.name, MAX(g.played_at) AS last FROM results r "
                "JOIN games g ON g.id = r.game_id GROUP BY r.name ORDER BY last"
            ).fetchall()
            for r in seen:
                _touch_players(conn, [r["name"]], r["last"])


def record_game(
    mode: str,
    rounds: int,
    min_entry: int,
    players: list[dict],
    db_path: Path | None = None,
    goal: str = "",
    end_mode: str = "rounds",
    target: int = 0,
    status: str = "finished",
) -> int:
    """Store a game. ``rounds`` is the number of rounds played;
    ``end_mode``/``target`` say how it ends ("rounds", or "points" at ``target``);
    ``status`` is "finished" or "abandoned" (quit early: kept out of leaderboards).

    ``players`` items need keys: name, score, result, best_turn, zilches.
    """
    played_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _connect(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO games (played_at, mode, goal, rounds, num_players, min_entry, "
            "end_mode, target, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                played_at, mode,
                goal or goal_label(end_mode, target if end_mode == "points" else rounds),
                rounds, len(players), min_entry, end_mode, target, status,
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
        _touch_players(conn, [p["name"] for p in players], played_at)
        return game_id


_SELECT = (
    "SELECT g.played_at, r.name, r.score, r.result, g.mode, g.goal, g.rounds, "
    "r.best_turn, r.zilches, r.turns FROM results r JOIN games g ON g.id = r.game_id "
)


_FINISHED = "g.status = 'finished' "


def _ranked(rows) -> list[dict]:
    return [{"rank": i + 1, **dict(r), "date": r["played_at"][:10]}
            for i, r in enumerate(rows)]


def game_types(db_path: Path | None = None) -> list[GameType]:
    """Every kind of game that has been played, rounds games first."""
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT DISTINCT end_mode, "
            "CASE end_mode WHEN 'points' THEN target ELSE rounds END AS value "
            "FROM games WHERE status = 'finished' ORDER BY end_mode DESC, value"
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
                _SELECT + "WHERE " + _FINISHED + "AND g.end_mode = 'points' AND g.target = ? "
                "AND r.score >= g.target "
                "ORDER BY g.rounds ASC, r.score DESC, g.played_at ASC LIMIT ?",
                (value, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                _SELECT + "WHERE " + _FINISHED + "AND g.end_mode = 'rounds' AND g.rounds = ? "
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
            _SELECT + "WHERE " + _FINISHED + "AND r.best_turn > 0 "
            "ORDER BY r.best_turn DESC, g.played_at ASC LIMIT ?",
            (limit,),
        ).fetchall()
    return _ranked(rows)


def commentary_records(game_type: GameType, names: list[str],
                       db_path: Path | None = None) -> dict:
    """What the commentary compares a game against (finished games only):

    * ``leaderboard``: the Top 5 for this game type (score, rounds, name)
    * ``top_turns``: the five best single turns ever, highest first
    * ``personal_turn``: each player's best turn ever, keyed by casefolded name
    * ``personal_best``: each player's best result in this game type
    """
    end_mode, value = game_type
    board = [{"name": r["name"], "score": r["score"], "rounds": r["rounds"]}
             for r in leaderboard(game_type, limit=5, db_path=db_path)]
    turns = [r["best_turn"] for r in top_turns(5, db_path=db_path)]
    personal_turn: dict[str, int] = {}
    personal_best: dict[str, dict] = {}
    with _connect(db_path) as conn:
        for name in names:
            key = name.casefold()
            row = conn.execute(
                "SELECT MAX(r.best_turn) AS best FROM results r JOIN games g "
                "ON g.id = r.game_id WHERE " + _FINISHED + "AND r.name = ? COLLATE NOCASE",
                (name,),
            ).fetchone()
            if row["best"]:
                personal_turn[key] = row["best"]
            if end_mode == "points":
                row = conn.execute(
                    "SELECT r.score, g.rounds FROM results r JOIN games g ON g.id = r.game_id "
                    "WHERE " + _FINISHED + "AND g.end_mode = 'points' AND g.target = ? "
                    "AND r.score >= g.target AND r.name = ? COLLATE NOCASE "
                    "ORDER BY g.rounds ASC, r.score DESC LIMIT 1",
                    (value, name),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT r.score, g.rounds FROM results r JOIN games g ON g.id = r.game_id "
                    "WHERE " + _FINISHED + "AND g.end_mode = 'rounds' AND g.rounds = ? "
                    "AND r.name = ? COLLATE NOCASE ORDER BY r.score DESC LIMIT 1",
                    (value, name),
                ).fetchone()
            if row:
                personal_best[key] = {"score": row["score"], "rounds": row["rounds"]}
    return {"leaderboard": board, "top_turns": turns,
            "personal_turn": personal_turn, "personal_best": personal_best}


def all_results(db_path: Path | None = None) -> list[dict]:
    """Every player's result from every game, newest first."""
    with _connect(db_path) as conn:
        rows = conn.execute(
            _SELECT + "ORDER BY g.played_at DESC, g.id DESC, r.score DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def player_stats(db_path: Path | None = None) -> list[dict]:
    """One row of overall stats per player name (see PLAYER_COLUMNS).

    Played and Zilches count every game; Abandoned counts games quit early.
    Scores, best turn and wins only count finished games; Win % is over
    finished multiplayer games (NO_VALUE if the player has none). Skunked
    counts finished multiplayer games the player ended with zero points.
    """
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT r.name AS name,
                   COUNT(*) AS played,
                   SUM(g.status = 'finished' AND r.result = 'Won') AS won,
                   SUM(g.status = 'finished' AND g.num_players > 1) AS multi,
                   SUM(g.status = 'abandoned') AS abandoned,
                   MAX(CASE WHEN g.status = 'finished' THEN r.score END) AS high_score,
                   MAX(CASE WHEN g.status = 'finished' THEN r.best_turn END) AS best_turn,
                   AVG(CASE WHEN g.status = 'finished' THEN r.score END) AS avg_score,
                   SUM(CASE WHEN g.status = 'finished' THEN r.score ELSE 0 END)
                       AS total_points,
                   SUM(r.zilches) AS zilches,
                   SUM(g.status = 'finished' AND g.num_players > 1 AND r.score = 0)
                       AS skunked,
                   MAX(g.played_at) AS last_played
            FROM results r JOIN games g ON g.id = r.game_id
            GROUP BY r.name COLLATE NOCASE
            ORDER BY played DESC, name COLLATE NOCASE
            """
        ).fetchall()
    out = []
    for r in rows:
        row = dict(r)
        multi = row.pop("multi") or 0
        row["win_pct"] = round(100 * row["won"] / multi) if multi else NO_VALUE
        for key in ("high_score", "best_turn"):
            if row[key] is None:
                row[key] = NO_VALUE
        row["last_played"] = row["last_played"][:10]  # date only
        avg = row["avg_score"]
        row["avg_score"] = NO_VALUE if avg is None else round(avg)
        out.append(row)
    return out


# -- player name pool -----------------------------------------------------------

DEFAULT_PLAYER_NAME = "Player"  # the unnamed solo player; never added to the pool
_PLACEHOLDER = re.compile(r"Player( \d+)?")  # "Player", "Player 2": default names


def is_placeholder_name(name: str) -> bool:
    return not name.strip() or bool(_PLACEHOLDER.fullmatch(name.strip()))


def _touch_players(conn: sqlite3.Connection, names: list[str], when: str) -> None:
    conn.executemany(
        "INSERT INTO players (name, last_used) VALUES (?, ?) "
        "ON CONFLICT(name) DO UPDATE SET last_used = excluded.last_used",
        [(n.strip(), when) for n in names if not is_placeholder_name(n)],
    )


def add_players(names: list[str], db_path: Path | None = None) -> None:
    """Add names to the pool (or mark them as just used)."""
    with _connect(db_path) as conn:
        _touch_players(conn, names, datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


def player_names(db_path: Path | None = None) -> list[str]:
    """The pool of known player names, most recently used first."""
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT name FROM players ORDER BY last_used DESC, name COLLATE NOCASE"
        ).fetchall()
    return [r["name"] for r in rows]


def delete_player(name: str, db_path: Path | None = None) -> None:
    """Remove a name from the pool. Their past games stay in the stats."""
    with _connect(db_path) as conn:
        conn.execute("DELETE FROM players WHERE name = ?", (name,))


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

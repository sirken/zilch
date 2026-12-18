"""UI text shared by the Qt and wx frontends."""

from __future__ import annotations

from .scoring import COMBOS

KEY_ROWS: list[tuple[str, str]] = [
    ("1 – 6", "Hold one more die showing that number (cycles back to none)"),
    ("Ctrl+1 – 6", "Hold / release every die showing that number"),
    ("A", "Hold all scoring dice / release all"),
    ("Space", "Roll (sets the held dice aside) / next turn"),
    ("Enter", "Bank your points and end the turn"),
    ("Ctrl+N", "New single player game"),
    ("Ctrl+M", "New multiplayer game"),
    ("O", "Options"),
    ("S", "Stats"),
    ("H", "Show this help"),
]

RULES = (
    "Roll six dice. After every roll, set aside at least one scoring die, then "
    "either roll the remaining dice or bank your turn total.\n\n"
    "If a roll contains no scoring dice — ZILCH! — you lose everything "
    "earned this turn.\n\n"
    "Hot dice: set aside all six dice and you roll all six again, "
    "keeping your turn total at risk.\n\n"
    "Getting on the board: your first banked turn must be worth at least 1,000 "
    "points. On by default in multiplayer (set when entering names); off by "
    "default in single player (see Options).\n\n"
    "The game ends either after a set number of rounds (10 by default) or, "
    "if chosen in Options, when a player reaches a points target (10,000 by "
    "default) — everyone else then gets one last turn. Highest score wins."
)

SCORING_ROWS: list[tuple[str, str]] = [(label, value) for _, label, value in COMBOS]


def fmt(n: int) -> str:
    return f"{n:,}"

"""UI text shared by the Qt and wx frontends."""

from __future__ import annotations

from .scoring import COMBOS

KEY_ROWS: list[tuple[str, str]] = [
    ("1 – 6", "Hold / release a die"),
    ("A", "Hold all scoring dice"),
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
    "Getting on the board (option): your first banked turn must be worth at "
    "least 1,000 points.\n\n"
    "The game lasts a set number of rounds (10 by default). Highest score wins."
)

SCORING_ROWS: list[tuple[str, str]] = [(label, value) for _, label, value in COMBOS]


def fmt(n: int) -> str:
    return f"{n:,}"

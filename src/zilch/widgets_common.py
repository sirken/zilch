"""Toolkit-neutral drawing data shared by the Qt and wx widgets."""

from __future__ import annotations

# Score progress bar colours.
BAR_TRACK = "#dfe4e8"
BAR_FILL = "#2e7d32"
BAR_PENDING = "#a5d6a7"
BAR_PAR = "#ffb300"
BAR_HEIGHT = 8
CHART_ROW_HEIGHT = 18
# Score column is at least this wide so bars don't shift as scores grow.
CHART_VALUE_SAMPLE = "000,000"

# Chart label colours by row kind.
CHART_LABEL_FG = {"player": "#37474f", "current": "#1565c0", "par": "#8d6e63"}

PIPS = {
    0: [],
    1: [(0.5, 0.5)],
    2: [(0.28, 0.28), (0.72, 0.72)],
    3: [(0.28, 0.28), (0.5, 0.5), (0.72, 0.72)],
    4: [(0.28, 0.28), (0.72, 0.28), (0.28, 0.72), (0.72, 0.72)],
    5: [(0.28, 0.28), (0.72, 0.28), (0.5, 0.5), (0.28, 0.72), (0.72, 0.72)],
    6: [(0.28, 0.28), (0.72, 0.28), (0.28, 0.5), (0.72, 0.5), (0.28, 0.72), (0.72, 0.72)],
}


def die_colors(held: bool, locked: bool, zilched: bool, dimmed: bool) -> tuple[str, str, str, int]:
    """(face, pip, border, border_width) — shared by the Qt and wx dice."""
    if locked:
        return "#bdbdbd", "#757575", "#9e9e9e", 1
    if zilched:
        return "#ffcdd2", "#b71c1c", "#c62828", 3
    if held:
        return "#ffe082", "#5d4037", "#ff8f00", 3
    if dimmed:
        return "#eeeeee", "#9e9e9e", "#bdbdbd", 1
    return "#fafafa", "#212121", "#9e9e9e", 1


# Commentary box.
COMMENTARY_BG = "#ffffff"
COMMENTARY_BORDER = "#cfd8dc"
COMMENTARY_LINES = 5
COMMENTARY_LINE_HEIGHT = 20
# Good news is green, bad news red, everything else neutral grey.
_GOOD_FG, _BAD_FG, _NEUTRAL_FG = "#2e7d32", "#c62828", "#37474f"
COMMENTARY_FG = {
    "info": _NEUTRAL_FG,
    "good": _GOOD_FG,
    "big": _GOOD_FG,
    "hot": _GOOD_FG,
    "record": _GOOD_FG,
    "bad": _BAD_FG,
}
# Opacity by age (newest line last); older lines fade toward the background.
COMMENTARY_FADE = [0.45, 0.58, 0.7, 0.85, 1.0]


def commentary_color(kind: str, age: int, total: int) -> tuple[int, int, int]:
    """RGB for a line ``age`` places from the newest of ``total`` shown lines."""
    fg = COMMENTARY_FG.get(kind, COMMENTARY_FG["info"])
    alpha = COMMENTARY_FADE[max(0, len(COMMENTARY_FADE) - 1 - age)]
    bg = COMMENTARY_BG
    f = [int(fg[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(bg[i:i + 2], 16) for i in (1, 3, 5)]
    return tuple(round(b[i] + (f[i] - b[i]) * alpha) for i in range(3))

# End-of-game summary: the best value in each row (multiplayer).
SUMMARY_BEST_BG = "#c8e6c9"
SUMMARY_BEST_FG = "#1b5e20"

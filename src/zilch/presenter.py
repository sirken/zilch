"""Toolkit-neutral view logic: what each frontend should display for a game.

Keeping this out of the Qt/wx modules means both UIs show identical text.
"""

from __future__ import annotations

from dataclasses import dataclass

from .game import Player, ZilchGame

TOTAL_FG = "#1a237e"
TEXT_FG = "#37474f"
ERROR_FG = "#c62828"
WARN_FG = "#e65100"


@dataclass
class DieView:
    value: int
    held: bool
    locked: bool
    zilched: bool
    dimmed: bool


def die_views(g: ZilchGame) -> list[DieView]:
    holdable = g.holdable
    return [
        DieView(
            value=g.dice[i],
            held=g.held[i],
            locked=g.locked[i],
            zilched=g.phase == "zilch" and not g.locked[i],
            dimmed=g.phase == "rolled" and not g.locked[i] and not holdable[i] and not g.held[i],
        )
        for i in range(len(g.dice))
    ]


def active_combos(g: ZilchGame) -> set[str]:
    return set(g.selection_combos) if g.phase == "rolled" else set()


HIGH_SCORE_TEXT = "🎉 New high score!"


def player_view(g: ZilchGame, p: Player, high_scorers: set[int] = frozenset()) -> tuple[str, bool, bool]:
    """(note, is_current, is_winner) for a player card."""
    multi = len(g.players) > 1
    winner = g.is_over and multi and p in g.winners()
    if g.is_over and g.players.index(p) in high_scorers:
        note = HIGH_SCORE_TEXT
        winner = True  # gold card for a new high score
    elif winner:
        note = "Winner!"
    elif g.is_over:
        note = f"Best turn {p.best_turn:,}"
    elif not p.on_board and g.min_entry:
        note = "Not on the board"
    else:
        note = f"Zilches: {p.zilches}"
    return note, (p is g.player and not g.is_over), winner


@dataclass
class ChartRow:
    label: str
    banked: float    # fraction of the bar, 0..1
    pending: float   # extra at-risk fraction drawn lighter
    value: str
    kind: str        # "player", "current" or "par"


def par_points(g: ZilchGame, best: dict | None) -> int | None:
    """Where the high-score game stood at the end of the turn being played now
    (or, once the game is over, after the same number of turns). This is the
    score to match by the time you bank. Uses the record's per-turn points, or
    a straight line if it has none."""
    if best is None:
        return None
    n = len(g.player.turns) + (0 if g.is_over else 1)
    turns = best.get("turns") or []
    if turns:
        return sum(turns[:n])
    if g.end_mode == "points":
        return round(min(1.0, n / max(1, best["rounds"])) * g.target)
    return round(min(1.0, n / max(1, g.rounds)) * best["score"])


def chart_rows(g: ZilchGame, best: dict | None = None) -> list[ChartRow]:
    """Bar-chart rows: one per player, plus a "High score" par row in single player.

    Full bar = the target (points games), the leader (multiplayer rounds games),
    or the high score / 1,000 a round (single player rounds games).
    """
    multi = len(g.players) > 1
    at_risk = g.potential_turn_total if g.phase == "rolled" else 0

    def live(p: Player) -> int:
        return p.score + (at_risk if p is g.player else 0)

    par = None if multi else par_points(g, best)
    if g.end_mode == "points":
        scale = g.target
    elif multi:
        scale = max(live(p) for p in g.players)
    else:
        scale = max(best["score"] if best else 1000 * g.rounds, live(g.player))
    scale = max(1, scale)

    rows = []
    for p in g.players:
        banked = min(1.0, p.score / scale)
        pending = 0.0
        value = f"{p.score:,}"
        if p is g.player and at_risk and not g.is_over:
            pending = min(1.0 - banked, at_risk / scale)
        current = p is g.player and not g.is_over and multi
        rows.append(ChartRow(p.name, banked, pending, value, "current" if current else "player"))
    if par is not None:
        rows.append(ChartRow("High score", min(1.0, par / scale), 0.0, f"{par:,}", "par"))
    return rows


def round_text(g: ZilchGame) -> str:
    if g.is_over:
        n = g.rounds_played
        return f"Game over after {n} round{'s' if n != 1 else ''}"
    multi = len(g.players) > 1
    who = f"  —  {g.player.name}'s turn" if multi else ""
    if g.end_mode == "points":
        if g.final_turns:
            leader = max(p.score for p in g.players)
            return f"Final turn for {g.player.name}  —  score to beat: {leader:,}"
        return f"Round {g.round}  —  first to {g.target:,}{who}"
    return f"Round {g.round} of {g.rounds}{who}"


def turn_text(g: ZilchGame) -> str:
    sel = g.selection_score
    if g.phase == "zilch":
        return f"Turn: {g.lost_total:,}  ✗"
    if g.phase == "rolled" and sel:
        text = f"Turn: {g.turn_total:,} + {sel:,} = {g.potential_turn_total:,}"
    else:
        text = f"Turn: {g.turn_total:,}"
    return text


def roll_label(g: ZilchGame) -> str:
    return {"zilch": "Next Turn  (Space)", "over": "New Game  (Space)"}.get(
        g.phase, "Roll  (Space)"
    )


def roll_enabled(g: ZilchGame) -> bool:
    return g.can_roll or g.phase in ("zilch", "over")


def hint(g: ZilchGame) -> tuple[str, str]:
    """(text, colour) for the line under the turn total: what the player can
    do next, a problem with the selection, or what banking now would give.
    (What happened is told by the commentary box.)"""
    if g.is_over:
        return "Press Space for a new game.", TEXT_FG
    if g.phase == "zilch":
        return "Press Space for the next turn.", ERROR_FG
    if g.phase == "ready":
        who = f"{g.player.name}, press" if len(g.players) > 1 else "Press"
        return f"{who} Space to roll.", TEXT_FG
    sel = g.selection_score
    if sel is None:
        return "Every held die must score.", ERROR_FG
    pending = g.potential_turn_total
    if g.needs_entry:
        if pending:
            return (f"Need {g.min_entry:,} this turn to get on the board "
                    f"({pending:,} so far).", WARN_FG)
        return f"Need {g.min_entry:,} this turn to get on the board.", WARN_FG
    if pending <= 0:
        return "Hold scoring dice: press a number, click a die, or A for all.", TEXT_FG
    return f"Total if banked: {g.player.score:,} → {g.player.score + pending:,}", TOTAL_FG


# -- end-of-game summary ------------------------------------------------------------

@dataclass
class SummaryRow:
    label: str
    cells: list[str]     # one per column
    best: set[int]       # columns to highlight (multiplayer only)


@dataclass
class SummaryTable:
    heading: str
    columns: list[str]   # player names, in finishing order
    rows: list[SummaryRow]


def _place_text(place: int) -> str:
    return {1: "1st", 2: "2nd", 3: "3rd"}.get(place, f"{place}th")


# (label, value(game, player), which is better: "high", "low" or None, multiplayer only)
# A value of None shows as a dash and is never highlighted.
_SUMMARY_ROWS = [
    ("Place", lambda g, p: 1 + sum(q.score > p.score for q in g.players), "low", True),
    ("Score", lambda g, p: p.score, "high", False),
    ("Best Turn", lambda g, p: p.best_turn if any(p.turns) else None, "high", False),
    ("Worst Turn", lambda g, p: min((t for t in p.turns if t), default=None), "high", False),
    ("Average Turn", lambda g, p: round(p.score / len(p.turns)) if p.turns else None,
     "high", False),
    ("Turns Banked", lambda g, p: (sum(1 for t in p.turns if t), len(p.turns)), "high", False),
    ("Total Zilches", lambda g, p: p.zilches, "low", False),
    ("Zilches in a Row", lambda g, p: p.zilch_streak, "low", False),
    ("Biggest Zilch Loss", lambda g, p: p.biggest_loss, "low", False),
    ("Points Lost to Zilches", lambda g, p: p.points_lost, "low", False),
    ("Total Hot Dice", lambda g, p: p.hot_dice, "high", False),
    ("Most Hot Dice in One Turn", lambda g, p: p.most_hot_dice, "high", False),
    ("Rolls", lambda g, p: p.rolls, None, False),
    ("Rounds in the Lead", lambda g, p: p.rounds_leading, "high", True),
    ("Rounds in Last Place", lambda g, p: p.rounds_last, "low", True),
    ("Biggest Lead", lambda g, p: p.biggest_lead, "high", True),
    ("Skunked", lambda g, p: p in g.skunked(), None, True),
]


def _summary_cell(label: str, value) -> str:
    if value is None:
        return "–"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if label == "Place":
        return _place_text(value)
    if label == "Turns Banked":
        return f"{value[0]} of {value[1]}"
    return f"{value:,}"


def _sort_key(value):
    """Comparable form of a value (Turns Banked compares the banked share)."""
    if isinstance(value, tuple):
        banked, total = value
        return banked / total if total else 0
    return value


def summary_heading(g: ZilchGame, high_scorers: set[int] = frozenset()) -> str:
    if len(g.players) == 1:
        text = f"Final score: {g.player.score:,}"
    else:
        w = g.winners()
        if len(w) > 1:
            text = f"Tie between {', '.join(p.name for p in w)} at {w[0].score:,}"
        else:
            text = f"{w[0].name} wins with {w[0].score:,}!"
    if high_scorers:
        names = " & ".join(g.players[i].name for i in sorted(high_scorers))
        text += f"   {HIGH_SCORE_TEXT}" if len(g.players) == 1 else f"   🎉 New high score: {names}"
    skunked = g.skunked()
    if skunked:
        names = " & ".join(p.name for p in skunked)
        text += f"\n🦨 {names} {'was' if len(skunked) == 1 else 'were'} skunked!"
    return text


def summary_table(g: ZilchGame, high_scorers: set[int] = frozenset()) -> SummaryTable:
    """Per-player stats for the game just played: players are columns, in
    finishing order. In multiplayer the best value in each row is marked
    (all tied: none)."""
    multi = len(g.players) > 1
    players = g.standings() if multi else list(g.players)
    rows = []
    for label, value_of, better, multi_only in _SUMMARY_ROWS:
        if multi_only and not multi:
            continue
        values = [value_of(g, p) for p in players]
        best: set[int] = set()
        keys = [_sort_key(v) for v in values if v is not None]
        if multi and better and keys and len(set(keys)) > 1:
            target = max(keys) if better == "high" else min(keys)
            best = {i for i, v in enumerate(values)
                    if v is not None and _sort_key(v) == target}
        rows.append(SummaryRow(label, [_summary_cell(label, v) for v in values], best))
    return SummaryTable(summary_heading(g, high_scorers), [p.name for p in players], rows)

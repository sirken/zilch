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
        return f"Turn: {g.turn_total:,} + {sel:,} = {g.potential_turn_total:,}"
    return f"Turn: {g.turn_total:,}"


def roll_label(g: ZilchGame) -> str:
    return {"zilch": "Next Turn  (Space)", "over": "New Game  (Space)"}.get(
        g.phase, "Roll  (Space)"
    )


def roll_enabled(g: ZilchGame) -> bool:
    return g.can_roll or g.phase in ("zilch", "over")


def status(g: ZilchGame, high_scorers: set[int] = frozenset()) -> tuple[str, str]:
    """(text, colour) for the status line."""
    if g.is_over and high_scorers:
        if len(g.players) == 1:
            how = (f"{g.target:,} in {g.rounds_played} rounds" if g.end_mode == "points"
                   else f"{g.player.score:,} points")
            return f"{HIGH_SCORE_TEXT}  {how}", WARN_FG
        names = " & ".join(g.players[i].name for i in sorted(high_scorers))
        text, _ = status(g)
        return f"{text}  🎉 New high score: {names}", WARN_FG
    if g.is_over:
        if len(g.players) == 1:
            return f"Game over — final score {g.player.score:,}", TOTAL_FG
        w = g.winners()
        if len(w) > 1:
            names = ", ".join(p.name for p in w)
            return f"Game over — tie between {names} at {w[0].score:,}", TOTAL_FG
        return f"Game over — {w[0].name} wins with {w[0].score:,}!", TOTAL_FG
    if g.phase == "zilch":
        return g.message, ERROR_FG
    if g.phase == "ready":
        prefix = f"{g.message}  " if g.message else ""
        who = f"{g.player.name}, press" if len(g.players) > 1 else "Press"
        return f"{prefix}{who} Space to roll.", TEXT_FG
    if g.hot_dice and not any(g.held):
        return g.message, WARN_FG
    sel = g.selection_score
    if sel is None:
        return "Every held die must score.", ERROR_FG
    if sel == 0:
        return "Hold scoring dice (press a number, click a die, or A for all).", TEXT_FG
    if g.needs_entry:
        return f"Need {g.min_entry:,} this turn to get on the board — keep rolling.", WARN_FG
    return "Roll the rest (Space) or bank (Enter).", TEXT_FG


def standings_text(g: ZilchGame) -> str:
    return "Final standings:\n\n" + "\n".join(
        f"{i + 1}. {p.name} — {p.score:,}" for i, p in enumerate(g.standings())
    )

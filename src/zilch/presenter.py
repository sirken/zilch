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


def player_view(g: ZilchGame, p: Player) -> tuple[str, bool, bool]:
    """(note, is_current, is_winner) for a player card."""
    multi = len(g.players) > 1
    winner = g.is_over and multi and p in g.winners()
    if winner:
        note = "Winner!"
    elif g.is_over:
        note = f"Best turn {p.best_turn:,}"
    elif not p.on_board and g.min_entry:
        note = "Not on the board"
    else:
        note = f"Zilches: {p.zilches}"
    return note, (p is g.player and not g.is_over), winner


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


def status(g: ZilchGame) -> tuple[str, str]:
    """(text, colour) for the status line."""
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

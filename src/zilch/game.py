"""Core Zilch game state, independent of any UI toolkit.

Turn flow
---------
* ``ready``  — the current player hasn't rolled yet this turn.
* ``rolled`` — dice are on the table; the player selects scoring dice
  (``held``) and then either rolls the rest or banks.
* ``zilch``  — the last roll had no scoring dice; the turn total is lost.
  The UI acknowledges it with :meth:`ZilchGame.end_zilch_turn`.
* ``over``   — every player has played every round.

Dice set aside earlier in the turn are ``locked``; dice picked from the
current roll are ``held``.  When all six dice have been set aside the player
has *hot dice* and rolls all six again, keeping the turn total at risk.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from . import scoring
from .scoring import NUM_DICE


@dataclass
class Player:
    name: str
    score: int = 0
    on_board: bool = False
    zilches: int = 0
    best_turn: int = 0
    turns: list[int] = field(default_factory=list)  # banked points per turn (0 = zilch)


class ZilchGame:
    def __init__(
        self,
        player_names: list[str],
        rounds: int = 10,
        min_entry: int = 1000,
        rng: random.Random | None = None,
    ):
        if not player_names:
            raise ValueError("need at least one player")
        self.rng = rng or random.Random()
        self.players = [Player(n) for n in player_names]
        self.rounds = rounds
        self.min_entry = min_entry
        self.current = 0
        self.round = 1
        self.phase = "ready"
        self.message = ""
        self._reset_dice()
        self.turn_total = 0
        self.lost_total = 0
        self.hot_dice = False

    # -- queries ----------------------------------------------------------------
    @property
    def mode(self) -> str:
        return "Single" if len(self.players) == 1 else "Multi"

    @property
    def player(self) -> Player:
        return self.players[self.current]

    @property
    def is_over(self) -> bool:
        return self.phase == "over"

    @property
    def held_values(self) -> list[int]:
        return [d for d, h in zip(self.dice, self.held) if h]

    @property
    def selection_score(self) -> int | None:
        """Points for the held dice: 0 if none held, None if not all of them score."""
        return scoring.score_selection(self.held_values)

    @property
    def selection_combos(self) -> tuple[str, ...]:
        return scoring.combos_for(self.held_values)

    @property
    def potential_turn_total(self) -> int:
        """Turn total including a valid current selection."""
        return self.turn_total + (self.selection_score or 0)

    def _selection_ok(self) -> bool:
        s = self.selection_score
        return s is not None and s > 0

    @property
    def can_roll(self) -> bool:
        if self.phase == "ready":
            return True
        return self.phase == "rolled" and self._selection_ok()

    @property
    def needs_entry(self) -> bool:
        """True while the current player is below the opening threshold this turn."""
        return (
            not self.player.on_board
            and self.potential_turn_total < self.min_entry
        )

    @property
    def can_bank(self) -> bool:
        return self.phase == "rolled" and self._selection_ok() and not self.needs_entry

    @property
    def available(self) -> list[bool]:
        """Dice from the current roll that may be held."""
        return [self.phase == "rolled" and not lk for lk in self.locked]

    @property
    def holdable(self) -> list[bool]:
        """Dice from the current roll that are part of the best scoring hold."""
        if self.phase != "rolled":
            return [False] * NUM_DICE
        return scoring.best_hold(self.dice, self.available)

    def standings(self) -> list[Player]:
        return sorted(self.players, key=lambda p: p.score, reverse=True)

    def winners(self) -> list[Player]:
        top = max(p.score for p in self.players)
        return [p for p in self.players if p.score == top]

    def results(self) -> list[dict]:
        """Per-player result rows for the stats database."""
        winners = self.winners()
        out = []
        for p in self.players:
            if len(self.players) == 1:
                result = "Solo"
            elif p in winners:
                result = "Tied" if len(winners) > 1 else "Won"
            else:
                place = 1 + sum(1 for q in self.players if q.score > p.score)
                result = {2: "2nd", 3: "3rd"}.get(place, f"{place}th")
            out.append(
                {
                    "name": p.name,
                    "score": p.score,
                    "result": result,
                    "best_turn": p.best_turn,
                    "zilches": p.zilches,
                }
            )
        return out

    # -- actions -----------------------------------------------------------------
    def toggle_hold(self, index: int) -> bool:
        if 0 <= index < NUM_DICE and self.available[index]:
            self.held[index] = not self.held[index]
            return True
        return False

    def hold_all(self) -> bool:
        """Hold every hold-able die (the best-scoring selection); clear the rest."""
        if self.phase != "rolled":
            return False
        hold = self.holdable
        changed = hold != self.held
        self.held = hold
        return changed

    def roll(self) -> list[int]:
        """Set aside the selection (if any) and roll the free dice.

        Returns the indices that were rolled (empty if the roll wasn't allowed).
        """
        if not self.can_roll:
            return []
        self.hot_dice = False
        self.message = ""
        if self.phase == "rolled":
            self._commit_selection()
            if all(self.locked):
                self.hot_dice = True
                self.locked = [False] * NUM_DICE
                self.message = "Hot dice! Rolling all six again."

        rolled = [i for i in range(NUM_DICE) if not self.locked[i]]
        for i in rolled:
            self.dice[i] = self.rng.randint(1, 6)
        self.held = [False] * NUM_DICE
        self.phase = "rolled"

        if scoring.is_zilch(self.dice[i] for i in rolled):
            self.phase = "zilch"
            self.lost_total = self.turn_total
            self.player.zilches += 1
            self.message = (
                f"ZILCH! {self.player.name} loses {self.lost_total:,} points."
                if self.lost_total
                else f"ZILCH! No scoring dice for {self.player.name}."
            )
        return rolled

    def bank(self) -> int | None:
        """Bank the turn total. Returns points banked, or None if not allowed."""
        if not self.can_bank:
            return None
        self._commit_selection()
        pts = self.turn_total
        p = self.player
        p.score += pts
        p.on_board = True
        p.best_turn = max(p.best_turn, pts)
        p.turns.append(pts)
        self.message = f"{p.name} banked {pts:,} points."
        self._next_turn()
        return pts

    def end_zilch_turn(self) -> bool:
        if self.phase != "zilch":
            return False
        self.player.turns.append(0)
        self._next_turn()
        return True

    # -- internals -------------------------------------------------------------------
    def _reset_dice(self) -> None:
        self.dice = [0] * NUM_DICE
        self.held = [False] * NUM_DICE
        self.locked = [False] * NUM_DICE

    def _commit_selection(self) -> None:
        self.turn_total += self.selection_score or 0
        self.locked = [lk or h for lk, h in zip(self.locked, self.held)]
        self.held = [False] * NUM_DICE

    def _next_turn(self) -> None:
        self._reset_dice()
        self.turn_total = 0
        self.lost_total = 0
        self.hot_dice = False
        self.current += 1
        if self.current >= len(self.players):
            self.current = 0
            self.round += 1
        if self.round > self.rounds:
            self.round = self.rounds
            self.phase = "over"
        else:
            self.phase = "ready"

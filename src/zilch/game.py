"""Core Zilch game state, independent of any UI toolkit.

Turn flow
---------
* ``ready``  — the current player hasn't rolled yet this turn.
* ``rolled`` — dice are on the table; the player selects scoring dice
  (``held``) and then either rolls the rest or banks.
* ``zilch``  — the last roll had no scoring dice; the turn total is lost.
  The UI acknowledges it with :meth:`ZilchGame.end_zilch_turn`.
* ``over``   — the game has ended.

Ending the game
---------------
* ``end_mode="rounds"`` — after every player has played ``rounds`` turns.
* ``end_mode="points"`` — once a player banks to ``target`` or more, every
  other player gets one final turn; then the game ends (highest score wins).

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
    # Extra per-game stats for the end-of-game summary (defaults: older saves load).
    rolls: int = 0
    hot_dice: int = 0            # total times all six dice scored
    most_hot_dice: int = 0       # most hot dice in a single turn
    zilch_streak: int = 0        # longest run of zilches in a row
    points_lost: int = 0         # turn points lost to zilches
    biggest_loss: int = 0        # most turn points lost to one zilch
    rounds_leading: int = 0      # multiplayer: rounds ended in the lead (ties count)
    rounds_last: int = 0         # multiplayer: rounds ended in last place (ties count)
    biggest_lead: int = 0        # multiplayer: biggest margin over second place


class ZilchGame:
    def __init__(
        self,
        player_names: list[str],
        rounds: int = 10,
        min_entry: int = 1000,
        rng: random.Random | None = None,
        end_mode: str = "rounds",
        target: int = 10000,
    ):
        if end_mode not in ("rounds", "points"):
            raise ValueError(f"bad end_mode {end_mode!r}")
        if not player_names:
            raise ValueError("need at least one player")
        self.rng = rng or random.Random()
        self.players = [Player(n) for n in player_names]
        self.rounds = rounds
        self.min_entry = min_entry
        self.end_mode = end_mode
        self.target = target
        # Index of the player who first reached the target (points mode).
        self.final_trigger: int | None = None
        self.current = 0
        self.round = 1
        self.phase = "ready"
        self.message = ""
        self._reset_dice()
        self.turn_total = 0
        self.lost_total = 0
        self.hot_dice = False
        self.turn_hot_dice = 0  # times this turn the player got hot dice
        # Things that just happened, for the commentary. Not saved; the UI drains it.
        self.events: list[dict] = []

    def drain_events(self) -> list[dict]:
        events, self.events = self.events, []
        return events

    def leaders(self) -> list[int]:
        """Indices of the players with the top score (empty if nobody has scored)."""
        top = max(p.score for p in self.players)
        return [i for i, p in enumerate(self.players) if p.score == top] if top > 0 else []

    # -- queries ----------------------------------------------------------------
    @property
    def mode(self) -> str:
        return "Single" if len(self.players) == 1 else "Multi"

    @property
    def goal_text(self) -> str:
        if self.end_mode == "points":
            return f"{self.target:,} pts"
        return f"{self.rounds} rounds"

    @property
    def game_type(self) -> tuple[str, int]:
        """(end_mode, rounds-or-target), matching db leaderboard game types."""
        return ("points", self.target) if self.end_mode == "points" else ("rounds", self.rounds)

    @property
    def final_turns(self) -> bool:
        """Points mode: someone has hit the target and the others get a last turn."""
        return self.final_trigger is not None and not self.is_over

    @property
    def rounds_played(self) -> int:
        return self.round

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

    def skunked(self) -> list[Player]:
        """Multiplayer players who finished the game with zero points."""
        if not self.is_over or len(self.players) < 2:
            return []
        return [p for p in self.players if p.score == 0]

    def winners(self) -> list[Player]:
        top = max(p.score for p in self.players)
        return [p for p in self.players if p.score == top]

    @property
    def has_progress(self) -> bool:
        """True once anyone has finished a turn (worth recording if abandoned)."""
        return any(p.turns for p in self.players)

    def results(self, abandoned: bool = False) -> list[dict]:
        """Per-player result rows for the stats database."""
        winners = self.winners()
        out = []
        for p in self.players:
            if abandoned:
                result = "Abandoned"
            elif len(self.players) == 1:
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
                    "turns": list(p.turns),
                }
            )
        return out

    # -- actions -----------------------------------------------------------------
    def toggle_hold(self, index: int) -> bool:
        if 0 <= index < NUM_DICE and self.available[index]:
            self.held[index] = not self.held[index]
            return True
        return False

    def toggle_face(self, face: int) -> bool:
        """Toggle every available die showing ``face``.

        If all of them are already held they're released; otherwise all are held.
        """
        idx = [i for i, ok in enumerate(self.available) if ok and self.dice[i] == face]
        if not idx:
            return False
        hold = not all(self.held[i] for i in idx)
        for i in idx:
            self.held[i] = hold
        return True

    def cycle_face(self, face: int) -> bool:
        """Hold one more available die showing ``face``.

        Cycles 0 -> 1 -> 2 -> ... -> all -> 0. Dice are taken left to right.
        """
        idx = [i for i, ok in enumerate(self.available) if ok and self.dice[i] == face]
        if not idx:
            return False
        count = (sum(self.held[i] for i in idx) + 1) % (len(idx) + 1)
        for n, i in enumerate(idx):
            self.held[i] = n < count
        return True

    def auto_select(
        self,
        only_option: bool = True,
        ones_and_fives: str = "none",
        all_valid: bool = False,
        triples: bool = False,
    ) -> bool:
        """After a roll, pre-select dice. Does nothing if the player has
        already held something.

        ``only_option``: hold the dice when the roll leaves no real choice
        (see :func:`scoring.only_option_hold`).
        ``ones_and_fives``: also hold 1s/5s: "all", "single" (one 1, else one
        5) or "none" (see :func:`scoring.ones_and_fives_hold`).
        ``triples``: hold every number rolled three or more times, even when
        other scoring dice are present.
        ``all_valid``: if every rolled die can be held together, hold them all
        (takes priority over the others).
        """
        if self.phase != "rolled" or any(self.held):
            return False
        if all_valid:
            free = [d for d, ok in zip(self.dice, self.available) if ok]
            if scoring.score_selection(free):
                self.held = list(self.available)
                return True
        hold = [False] * NUM_DICE
        if only_option:
            hold = scoring.only_option_hold(self.dice, self.available) or hold
        if triples:
            extra = scoring.triples_hold(self.dice, self.available)
            hold = [a or b for a, b in zip(hold, extra)]
        if ones_and_fives != "none":
            extra = scoring.ones_and_fives_hold(self.dice, self.available, ones_and_fives)
            hold = [a or b for a, b in zip(hold, extra)]
        if not any(hold):
            return False
        self.held = hold
        return True

    def hold_all(self) -> bool:
        """Hold every hold-able die (the best-scoring selection), or, if that
        selection is already held, release everything."""
        if self.phase != "rolled":
            return False
        hold = self.holdable
        if any(hold) and hold == self.held:
            self.held = [False] * NUM_DICE
        else:
            self.held = hold
        return True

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
                self.turn_hot_dice += 1
                self.player.hot_dice += 1
                self.player.most_hot_dice = max(self.player.most_hot_dice, self.turn_hot_dice)
                self.locked = [False] * NUM_DICE
                self.message = "Hot dice! Rolling all six again."
                self.events.append({"type": "hot_dice", "player": self.current,
                                    "count": self.turn_hot_dice,
                                    "turn_total": self.turn_total})

        self.player.rolls += 1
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
            streak = 1
            for pts in reversed(self.player.turns):
                if pts:
                    break
                streak += 1
            p = self.player
            p.zilch_streak = max(p.zilch_streak, streak)
            p.points_lost += self.lost_total
            p.biggest_loss = max(p.biggest_loss, self.lost_total)
            self.events.append({"type": "zilch", "player": self.current,
                                "lost": self.lost_total, "hot_dice": self.turn_hot_dice,
                                "streak": streak})
        return rolled

    def bank(self) -> int | None:
        """Bank the turn total. Returns points banked, or None if not allowed."""
        if not self.can_bank:
            return None
        self._commit_selection()
        pts = self.turn_total
        p = self.player
        leaders_before = self.leaders()
        before = p.score
        first_on_board = bool(self.min_entry) and not p.on_board
        p.score += pts
        p.on_board = True
        p.best_turn = max(p.best_turn, pts)
        p.turns.append(pts)
        self.message = f"{p.name} banked {pts:,} points."
        self.events.append({"type": "bank", "player": self.current, "points": pts,
                            "hot_dice": self.turn_hot_dice, "before": before,
                            "after": p.score, "leaders_before": leaders_before,
                            "first_on_board": first_on_board})
        if (
            self.end_mode == "points"
            and self.final_trigger is None
            and p.score >= self.target
        ):
            self.final_trigger = self.current
            if len(self.players) > 1:
                self.events.append({"type": "target_reached", "player": self.current})
            if len(self.players) > 1:
                self.message += f" {p.name} reached {self.target:,} — everyone else gets one last turn!"
        self._next_turn()
        return pts

    def end_zilch_turn(self) -> bool:
        if self.phase != "zilch":
            return False
        self.player.turns.append(0)
        self.events.append({"type": "zilch_end", "player": self.current})
        self._next_turn()
        return True

    # -- persistence ---------------------------------------------------------------
    _STATE_FIELDS = (
        "rounds", "min_entry", "end_mode", "target", "final_trigger", "current",
        "round", "phase", "message", "dice", "held", "locked", "turn_total",
        "lost_total", "hot_dice", "turn_hot_dice",
    )
    _STATE_DEFAULTS = {"turn_hot_dice": 0}  # fields newer than some saved games

    def to_dict(self) -> dict:
        """JSON-serialisable snapshot of the whole game (for resuming later)."""
        data = {k: getattr(self, k) for k in self._STATE_FIELDS}
        data["players"] = [vars(p).copy() for p in self.players]
        return data

    @classmethod
    def from_dict(cls, data: dict, rng: random.Random | None = None) -> "ZilchGame":
        players = data["players"]
        g = cls([p["name"] for p in players], rng=rng,
                end_mode=data["end_mode"], target=data["target"])
        g.players = [Player(**p) for p in players]
        for k in cls._STATE_FIELDS:
            setattr(g, k, data[k] if k in data else cls._STATE_DEFAULTS[k])
        if not (0 <= g.current < len(g.players)) or g.phase not in (
            "ready", "rolled", "zilch", "over"
        ):
            raise ValueError("corrupt saved game")
        for k in ("dice", "held", "locked"):
            if len(getattr(g, k)) != NUM_DICE:
                raise ValueError("corrupt saved game")
        return g

    def record_info(self, abandoned: bool = False) -> dict:
        """Keyword arguments for :func:`zilch.db.record_game`. ``abandoned``
        records a game that was quit before it ended."""
        return {
            "mode": self.mode,
            # An abandoned game counts the rounds anyone actually played.
            "rounds": (max(len(p.turns) for p in self.players) if abandoned
                       else self.rounds_played),
            "min_entry": self.min_entry,
            "players": self.results(abandoned),
            "status": "abandoned" if abandoned else "finished",
            "goal": self.goal_text,
            "end_mode": self.end_mode,
            "target": self.target if self.end_mode == "points" else 0,
        }

    # -- internals -------------------------------------------------------------------
    def _reset_dice(self) -> None:
        self.dice = [0] * NUM_DICE
        self.held = [False] * NUM_DICE
        self.locked = [False] * NUM_DICE

    def _commit_selection(self) -> None:
        self.turn_total += self.selection_score or 0
        self.locked = [lk or h for lk, h in zip(self.locked, self.held)]
        self.held = [False] * NUM_DICE

    def _tally_round(self) -> None:
        """Multiplayer: note who ended the round in the lead and in last place."""
        if len(self.players) < 2:
            return
        scores = [p.score for p in self.players]
        top, bottom = max(scores), min(scores)
        if top == bottom:
            return  # all level: nobody leads or trails
        for p in self.players:
            if p.score == top:
                p.rounds_leading += 1
            if p.score == bottom:
                p.rounds_last += 1
        leaders = [p for p in self.players if p.score == top]
        if len(leaders) == 1:
            second = max(s for s in scores if s != top)
            leaders[0].biggest_lead = max(leaders[0].biggest_lead, top - second)

    def _next_turn(self) -> None:
        self._reset_dice()
        self.turn_total = 0
        self.lost_total = 0
        self.hot_dice = False
        self.turn_hot_dice = 0
        nxt = (self.current + 1) % len(self.players)
        if self.end_mode == "points":
            over = self.final_trigger is not None and nxt == self.final_trigger
        else:
            over = nxt == 0 and self.round >= self.rounds
        if nxt == 0 or over:
            self._tally_round()
        if over:
            self.phase = "over"
            return
        self.current = nxt
        if nxt == 0:
            self.round += 1
            if self.end_mode == "rounds" and self.round == self.rounds and self.rounds > 1:
                self.events.append({"type": "final_round"})
        self.phase = "ready"

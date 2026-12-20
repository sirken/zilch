"""Running commentary: turns game events into a few lines of colourful text.

The game records what happened (``ZilchGame.events``); a :class:`Commentator`
drains those events, picks a random phrase for each, and keeps the last few
lines for the UI's commentary box. Toolkit-neutral, so both UIs say the same.

Phrases use ``str.format`` fields: {name} {pts} {total} {lost} {n} {nth}
{other} {turn} {score} {margin} {goal} {rank} {target} {names}.
They avoid pronouns, since the game doesn't know anyone's.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from . import db
from .game import ZilchGame

MAX_LINES = 5

# Line kinds (the UI colours them).
INFO, GOOD, BIG, BAD, HOT, RECORD = "info", "good", "big", "bad", "hot", "record"
COMMENTARY_KINDS = (INFO, GOOD, BIG, BAD, HOT, RECORD)


@dataclass
class Line:
    text: str
    kind: str = INFO


# -- phrase banks ---------------------------------------------------------------

# Banked turns, by size: (lowest points, category).
BANK_TIERS: list[tuple[int, str]] = [
    (5000, "crazy"),
    (4000, "ridiculous"),
    (3000, "shocking"),
    (2000, "very_high"),
    (1000, "high"),
    (350, "average"),
    (150, "low"),
    (0, "super_low"),
]
BANK_KINDS = {
    "super_low": INFO, "low": INFO, "average": GOOD, "high": GOOD,
    "very_high": BIG, "shocking": BIG, "ridiculous": BIG, "crazy": BIG,
}

PHRASES: dict[str, list[str]] = {
    # -- banking ----------------------------------------------------------------
    "super_low": [
        "{name} claims a pathetic {pts} points.",
        "{name} adds {pts} measly points to the scoreboard.",
        "{name} aims low and keeps a measly {pts} points.",
        "{name} plays it extra safe and banks {pts}.",
        "{name} tiptoes forward with {pts} points.",
        "A cautious {pts} points for {name}. Every little bit helps?",
        "{name} settles for {pts} points. Bold strategy.",
        "{name} scrapes together {pts} points.",
    ],
    "low": [
        "{name} inches forward with {pts} points.",
        "{name} adds {pts} points.",
        "{name} pockets a modest {pts}.",
        "{name} takes the safe {pts} points.",
        "{name} nudges the score up by {pts}.",
        "{name} banks {pts}. Slow and steady.",
        "{name} plays it safe with {pts} points.",
    ],
    "average": [
        "{name} adds {pts} points.",
        "{name}'s score increases by {pts}.",
        "{name} banks a respectable {pts}.",
        "{name} collects {pts} points.",
        "A solid {pts} points for {name}.",
        "{name} moves up to {total} with {pts} points.",
        "{name} tucks away {pts} points.",
    ],
    "high": [
        "{name} banks a big {pts} points!",
        "Nice! {name} racks up {pts} points.",
        "{name} pushes the luck and walks away with {pts}!",
        "{name} jumps to {total} with a {pts}-point turn!",
        "Big turn! {pts} points for {name}.",
        "{name} cashes in {pts} points.",
        "{name} makes it count with {pts} points.",
    ],
    "very_high": [
        "{name} hauls in a whopping {pts} points!",
        "Huge turn! {name} piles up {pts} points.",
        "{name} is rolling hot with {pts} points!",
        "{pts} points! {name} makes it look easy.",
        "{name} rakes in {pts}. The crowd goes wild!",
        "{name} launches up to {total} with {pts} points!",
    ],
    "shocking": [
        "{name} shocks everyone with {pts} points!",
        "Jaws drop as {name} banks {pts} points!",
        "{name} stuns the table with a {pts}-point turn!",
        "Did that just happen? {pts} points for {name}!",
        "{name} defies the odds and banks {pts}!",
        "Nobody saw that coming, least of all {name}: {pts} points!",
    ],
    "ridiculous": [
        "{name} banks a ridiculous {pts} points!",
        "{pts} points?! {name} has lost all fear.",
        "Absurd! {name} walks off with {pts} points.",
        "{name} rolls and rolls and banks a ridiculous {pts}!",
        "Someone check those dice: {pts} points for {name}!",
    ],
    "crazy": [
        "Absolutely crazy! {name} banks {pts} points!",
        "{name} goes nuclear with {pts} points!",
        "{pts} points! {name} will be telling this story for years.",
        "Unbelievable! {name} turns one turn into {pts} points!",
        "{name} breaks the dice with a {pts}-point turn!",
    ],
    "first_on_board": [
        "{name} gets on the board with {pts} points!",
        "{name} is on the board! {pts} points to start.",
        "{name} breaks through with {pts} and gets on the board.",
        "{pts} points, and {name} is finally on the board.",
    ],
    # -- hot dice ---------------------------------------------------------------
    "hot_live_1": [
        "🔥 Hot dice! {name} picks up all six again.",
        "🔥 Hot dice! {name} keeps the turn alive with six fresh dice.",
        "🔥 All six dice scored! {name} rolls them all again.",
        "🔥 Hot dice for {name}, with {turn} points riding on it.",
    ],
    "hot_live_2": [
        "🔥 Hot dice again! {name} has {turn} on the line.",
        "🔥 Hot dice twice! {name} keeps pushing.",
        "🔥 Another round of hot dice for {name}. {turn} and climbing.",
    ],
    "hot_live_many": [
        "🔥 Hot dice number {n}! {name} is on fire.",
        "🔥 {n} hot dice and counting for {name}!",
        "🔥 {name} gets hot dice for the {nth} time this turn!",
    ],
    "hot_bank_1": [
        "{name} takes a risk and it pays off, hot dice and {pts} points!",
        "Hot dice pay off! {name} banks {pts}.",
        "{name} rides the hot dice to {pts} points.",
        "{name} rolls all six again and cashes in {pts}.",
    ],
    "hot_bank_2": [
        "Double hot dice! {name} banks {pts} points.",
        "{name} goes around twice with hot dice for {pts} points!",
        "Two hot dice in one turn! {name} cashes in {pts}.",
    ],
    "hot_bank_many": [
        "{name} gets super lucky with {n} hot dice and {pts} points!",
        "{n} hot dice in one turn! {name} banks {pts}.",
        "{name} is unstoppable: {n} hot dice, {pts} points!",
    ],
    # -- zilches ----------------------------------------------------------------
    "zilch_nothing": [
        "Zilch! Nothing for {name}.",
        "{name} rolls a zilch. Not a single scoring die.",
        "Zilch! {name} comes up empty.",
        "{name} whiffs. Zilch.",
        "No luck for {name}: zilch.",
    ],
    "zilch_small": [
        "Zilch! {name} drops {lost} points.",
        "{name} pushes it and loses {lost} to a zilch.",
        "Zilch! There go {name}'s {lost} points.",
        "{name} rolls one too many times and loses {lost}.",
    ],
    "zilch_big": [
        "Ouch! {name} zilches away {lost} points.",
        "Zilch! {name} watches {lost} points vanish.",
        "Greed strikes! {name} loses {lost} points.",
        "{name} should have banked: {lost} points gone.",
    ],
    "zilch_huge": [
        "Disaster! {name} zilches and loses {lost} points!",
        "{lost} points gone in a flash! A brutal zilch for {name}.",
        "The dice giveth and the dice taketh away: {name} loses {lost}.",
        "Heartbreak! {name} zilches with {lost} on the line.",
    ],
    "zilch_hot": [
        "The hot dice go cold! {name} loses {lost} points.",
        "{name} pushes past the hot dice and loses {lost}.",
        "Hot dice, then heartbreak: {name} zilches away {lost}.",
    ],
    "zilch_streak": [
        "That's {n} zilches in a row for {name}.",
        "{name} zilches for the {nth} turn in a row. Ouch.",
        "{n} straight zilches. The dice have it in for {name}.",
    ],
    # -- the lead (multiplayer) -------------------------------------------------
    "lead_first": [
        "{name} takes the early lead.",
        "{name} grabs the lead.",
        "{name} jumps out in front.",
    ],
    "lead_take": [
        "{name} takes the lead from {other}!",
        "{name} jumps past {other} into first place!",
        "New leader! {name} overtakes {other}.",
        "{name} snatches the lead from {other}.",
    ],
    "lead_break_tie": [
        "{name} breaks the tie and takes the lead!",
        "{name} pulls clear of the pack into first.",
    ],
    "lead_tie": [
        "{name} ties {other} for the lead!",
        "Dead even! {name} catches {other} at the top.",
        "{name} draws level with {other}.",
    ],
    # -- records ----------------------------------------------------------------
    "turn_all_time": [
        "🏆 {name} sets a new all-time best turn: {pts} points!",
        "🏆 Record! That's the biggest turn ever: {pts} by {name}!",
    ],
    "turn_top5": [
        "⭐ {name} lands a Top 5 turn of all time!",
        "⭐ That {pts} makes the Top 5 Turns list for {name}!",
    ],
    "turn_personal": [
        "⭐ {name} scores a new personal best turn!",
        "⭐ A career-best turn for {name}: {pts} points!",
    ],
    "turn_game": [
        "That's the biggest turn of the game so far.",
        "{name} has the turn of the game so far!",
    ],
    # -- single-player pace -----------------------------------------------------
    "pace_ahead": [
        "{name} pulls ahead of the record pace!",
        "{name} is now ahead of the high-score pace.",
    ],
    "pace_behind": [
        "{name} falls behind the record pace.",
        "{name} slips behind the high-score pace.",
    ],
    # -- game flow --------------------------------------------------------------
    "final_round_multi": [
        "Final round! Last chance, everyone.",
        "Here comes the final round!",
    ],
    "final_round_single": [
        "Final round! Make it count, {name}.",
        "Last round, {name}. Now or never.",
    ],
    "target_reached": [
        "{name} reaches {target}! Everyone else gets one last turn.",
        "{name} crosses {target}! One last turn for everyone else.",
    ],
    "over_single": [
        "Game over! {name} finishes with {score}.",
        "That's the game. {name}'s final score: {score}.",
    ],
    "over_win": [
        "{name} wins with {score}!",
        "Victory for {name} with {score} points!",
        "{name} takes the game with {score}!",
    ],
    "over_close": [
        "{name} squeaks out a win by {margin} points!",
        "What a finish! {name} wins by just {margin}.",
    ],
    "over_blowout": [
        "{name} cruises to victory by {margin} points.",
        "A blowout! {name} wins by {margin}.",
    ],
    "over_tie": [
        "It's a tie! {names} share the win at {score}.",
        "Dead heat! {names} tie at {score}.",
    ],
    "skunked": [
        "🦨 {names} got skunked!",
        "🦨 Skunked! {names} finished with zero points.",
        "🦨 {names} never got off the ground: skunked!",
    ],
    "high_score": [
        "🏆 {name} sets a new high score for a {goal}!",
        "🏆 New record! {name}'s {score} is the best {goal} ever!",
    ],
    "top5_score": [
        "🎉 {name} gets a Top 5 high score!",
        "🎉 {name}'s {score} is the #{rank} {goal} ever!",
        "🎉 {name} earns a spot in the Top 5 for a {goal}!",
    ],
    "personal_best": [
        "⭐ {name} sets a new personal best for a {goal}!",
        "⭐ Career best! {name}'s best {goal} yet.",
    ],
}


# -- helpers --------------------------------------------------------------------

def bank_tier(points: int) -> str:
    return next(cat for low, cat in BANK_TIERS if points >= low)


def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def join_names(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def goal_phrase(g: ZilchGame) -> str:
    """'10-round game' / 'race to 10,000' (for 'the best ... ever')."""
    if g.end_mode == "points":
        return f"race to {g.target:,}"
    return f"{g.rounds}-round game"


def goal_desc(g: ZilchGame) -> str:
    return f"first to {g.target:,}" if g.end_mode == "points" else f"{g.rounds} rounds"


def _better(g: ZilchGame, score: int, rounds: int, than: dict) -> bool:
    """Whether a final result beats a recorded one for this game type."""
    if g.end_mode == "points":
        return score >= g.target and (rounds, -score) < (than["rounds"], -than["score"])
    return score > than["score"]


@dataclass
class Records:
    """Previous bests to compare against (see db.commentary_records)."""
    leaderboard: list[dict] = field(default_factory=list)
    top_turns: list[int] = field(default_factory=list)
    personal_turn: dict[str, int] = field(default_factory=dict)
    personal_best: dict[str, dict] = field(default_factory=dict)
    par_turns: list[int] | None = None  # the #1 game's per-turn points (single player)


class Commentator:
    def __init__(self, records: Records | None = None, rng: random.Random | None = None,
                 lines: list[Line] | None = None):
        self.records = records or Records()
        self.rng = rng or random.Random()
        self.lines: list[Line] = list(lines or [])[-MAX_LINES:]
        self._last: dict[str, int] = {}     # category -> last phrase index used
        self._ahead: bool | None = None     # single player: ahead of the record pace?

    # -- output -------------------------------------------------------------------
    def say(self, category: str, kind: str = INFO, **fields) -> None:
        options = PHRASES[category]
        idx = self.rng.randrange(len(options))
        if len(options) > 1 and idx == self._last.get(category):
            idx = (idx + 1 + self.rng.randrange(len(options) - 1)) % len(options)
        self._last[category] = idx
        fields = {k: f"{v:,}" if isinstance(v, int) else v for k, v in fields.items()}
        self.add(options[idx].format(**fields), kind)

    def add(self, text: str, kind: str = INFO) -> None:
        self.lines.append(Line(text, kind))
        del self.lines[:-MAX_LINES]

    def to_list(self) -> list[list[str]]:
        return [[ln.text, ln.kind] for ln in self.lines]

    @staticmethod
    def lines_from_list(data) -> list[Line]:
        try:
            return [Line(str(t), str(k)) for t, k in data]
        except (TypeError, ValueError):
            return []

    # -- game lifecycle -------------------------------------------------------------
    def start(self, g: ZilchGame, best: dict | None = None) -> None:
        """Announce a new game (``best``: the result to beat, single player)."""
        names = [p.name for p in g.players]
        if len(names) == 1:
            self.add(f"New game: {goal_desc(g)}. Good luck, {names[0]}!")
            if best:
                how = (f"{g.target:,} in {best['rounds']} rounds" if g.end_mode == "points"
                       else f"{best['score']:,}")
                self.add(f"Score to beat: {how} by {best['name']}.")
        else:
            self.add(f"New game: {join_names(names)}, {goal_desc(g)}. Good luck, everyone!")

    def consume(self, g: ZilchGame) -> bool:
        """Comment on everything that's happened since the last call."""
        events = g.drain_events()
        for ev in events:
            handler = getattr(self, f"_on_{ev['type']}", None)
            if handler:
                handler(g, ev)
        return bool(events)

    def game_over(self, g: ZilchGame) -> None:
        if len(g.players) == 1:
            p = g.player
            self.say("over_single", INFO, name=p.name, score=p.score)
        else:
            ranked = g.standings()
            winners = g.winners()
            if len(winners) > 1:
                self.say("over_tie", GOOD, names=join_names([w.name for w in winners]),
                         score=winners[0].score)
            else:
                w = winners[0]
                margin = w.score - ranked[1].score
                cat = ("over_close" if margin < 500 else
                       "over_blowout" if margin >= 3000 else "over_win")
                self.say(cat, GOOD, name=w.name, score=w.score, margin=margin)
            skunked = g.skunked()
            if skunked:
                self.say("skunked", BAD, names=join_names([p.name for p in skunked]))
        self._game_records(g)

    # -- event handlers -------------------------------------------------------------
    def _on_hot_dice(self, g: ZilchGame, ev: dict) -> None:
        n = ev["count"]
        cat = "hot_live_1" if n == 1 else "hot_live_2" if n == 2 else "hot_live_many"
        self.say(cat, HOT, name=g.players[ev["player"]].name, n=n, nth=ordinal(n),
                 turn=ev["turn_total"])

    def _on_zilch(self, g: ZilchGame, ev: dict) -> None:
        name, lost = g.players[ev["player"]].name, ev["lost"]
        if ev["hot_dice"] and lost:
            cat = "zilch_hot"
        elif lost == 0:
            cat = "zilch_nothing"
        elif lost < 500:
            cat = "zilch_small"
        elif lost < 2000:
            cat = "zilch_big"
        else:
            cat = "zilch_huge"
        self.say(cat, BAD, name=name, lost=lost)
        if ev.get("streak", 1) >= 3:
            n = ev["streak"]
            self.say("zilch_streak", BAD, name=name, n=n, nth=ordinal(n))

    def _on_zilch_end(self, g: ZilchGame, ev: dict) -> None:
        self._pace(g, ev["player"])

    def _on_bank(self, g: ZilchGame, ev: dict) -> None:
        idx, pts = ev["player"], ev["points"]
        p = g.players[idx]
        fields = dict(name=p.name, pts=pts, total=ev["after"])
        n = ev["hot_dice"]
        if n:
            cat = "hot_bank_1" if n == 1 else "hot_bank_2" if n == 2 else "hot_bank_many"
            self.say(cat, HOT, n=n, **fields)
        elif ev["first_on_board"]:
            self.say("first_on_board", GOOD, **fields)
        else:
            tier = bank_tier(pts)
            self.say(tier, BANK_KINDS[tier], **fields)
        self._turn_records(g, idx, pts)
        if len(g.players) > 1:
            self._lead(g, idx, ev["leaders_before"])
        self._pace(g, idx)

    def _on_target_reached(self, g: ZilchGame, ev: dict) -> None:
        self.say("target_reached", BIG, name=g.players[ev["player"]].name, target=g.target)

    def _on_final_round(self, g: ZilchGame, ev: dict) -> None:
        if len(g.players) == 1:
            self.say("final_round_single", INFO, name=g.player.name)
        else:
            self.say("final_round_multi", INFO)

    # -- notable moments -------------------------------------------------------------
    def _turn_records(self, g: ZilchGame, idx: int, pts: int) -> None:
        """At most one line: the biggest record this turn breaks."""
        rec = self.records
        name = g.players[idx].name
        key = name.casefold()
        top = rec.top_turns
        previous_turns = [t for i, q in enumerate(g.players) for t in
                          (q.turns[:-1] if i == idx else q.turns)]
        if top and pts > top[0]:
            self.say("turn_all_time", RECORD, name=name, pts=pts)
        elif len(top) >= 5 and pts > top[4]:
            self.say("turn_top5", RECORD, name=name, pts=pts)
        elif key in rec.personal_turn and pts > rec.personal_turn[key]:
            self.say("turn_personal", RECORD, name=name, pts=pts)
        elif pts >= 1000 and len(previous_turns) >= 3 and pts > max(previous_turns):
            self.say("turn_game", GOOD, name=name, pts=pts)
        # Later turns this game are measured against this one.
        if len(top) < 5 or pts > top[-1]:
            rec.top_turns = sorted(top + [pts], reverse=True)[:5]
        if key in rec.personal_turn:
            rec.personal_turn[key] = max(rec.personal_turn[key], pts)

    def _lead(self, g: ZilchGame, idx: int, before: list[int]) -> None:
        after = g.leaders()
        name = g.players[idx].name
        if idx not in after or before == after:
            return
        if after == [idx]:
            if not before:
                self.say("lead_first", GOOD, name=name)
            elif len(before) == 1:
                self.say("lead_take", GOOD, name=name, other=g.players[before[0]].name)
            elif idx in before:
                self.say("lead_break_tie", GOOD, name=name)
            else:
                self.say("lead_take", GOOD, name=name,
                         other=join_names([g.players[i].name for i in before]))
        elif idx not in before:
            others = [g.players[i].name for i in after if i != idx]
            self.say("lead_tie", GOOD, name=name, other=join_names(others))

    def _pace(self, g: ZilchGame, idx: int) -> None:
        """Single player: note crossing above or below the record game's pace."""
        par = self.records.par_turns
        if len(g.players) != 1 or not par:
            return
        p = g.players[idx]
        n = len(p.turns)
        if n > len(par):
            return
        ahead = p.score >= sum(par[:n])
        if self._ahead is not None and ahead != self._ahead:
            self.say("pace_ahead" if ahead else "pace_behind", GOOD if ahead else BAD,
                     name=p.name)
        self._ahead = ahead

    def _game_records(self, g: ZilchGame) -> None:
        board = self.records.leaderboard
        goal = goal_phrase(g)
        rounds = g.rounds_played
        for p in g.standings():
            if g.end_mode == "points" and p.score < g.target:
                continue
            fields = dict(name=p.name, score=p.score, goal=goal)
            better = [b for b in board if not _better(g, p.score, rounds, b)]
            rank = len(better) + 1
            if board and rank == 1:
                self.say("high_score", RECORD, **fields)
            elif rank <= min(5, len(board)):
                self.say("top5_score", RECORD, rank=rank, **fields)
            else:
                mine = self.records.personal_best.get(p.name.casefold())
                if mine and _better(g, p.score, rounds, mine):
                    self.say("personal_best", RECORD, **fields)


def make_commentator(game: ZilchGame, best: dict | None,
                     lines: list[Line] | None = None) -> Commentator:
    """A commentator for ``game`` with records from the stats database.
    ``best``: the #1 result for this game type. ``lines``: commentary to
    restore for a resumed game; without it, a new game is announced."""
    rec = Records(**db.commentary_records(game.game_type, [p.name for p in game.players]))
    if len(game.players) == 1 and best and best.get("turns"):
        rec.par_turns = best["turns"]
    c = Commentator(rec, lines=lines)
    if lines is None:
        c.start(game, best if len(game.players) == 1 else None)
    game.drain_events()  # nothing before now is news
    return c

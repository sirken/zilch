"""Pure Zilch scoring functions (no UI, no state).

Rules follow https://officialgamerules.org/game-rules/zilch/ :

  Single 1 ............ 100        Three pairs ............... 500
  Single 5 ............  50        Four of a kind + a pair ... 500
  Three of a kind ..... face x 100 (three 1s = 1,000)
  Four of a kind ...... 2 x three of a kind
  Five of a kind ...... 2 x four of a kind
  Six of a kind ....... 2 x five of a kind
  Two triplets ........ 1,000      Straight 1-2-3-4-5-6 ...... 2,000

Every set-aside selection must score in full: a selection is only valid if
all of its dice can be partitioned into scoring combinations.  When several
partitions exist the highest-scoring one is used.
"""

from __future__ import annotations

from collections import Counter
from functools import lru_cache
from itertools import product
from typing import Iterable

NUM_DICE = 6

# Combination keys -> (label, value description) for the on-screen reference.
COMBOS: list[tuple[str, str, str]] = [
    ("single_1", "Single 1", "100"),
    ("single_5", "Single 5", "50"),
    ("three_kind", "Three of a kind", "face × 100  (1s: 1,000)"),
    ("four_kind", "Four of a kind", "2 × three of a kind"),
    ("five_kind", "Five of a kind", "2 × four of a kind"),
    ("six_kind", "Six of a kind", "2 × five of a kind"),
    ("three_pairs", "Three pairs", "500"),
    ("four_pair", "Four of a kind + pair", "500"),
    ("two_triples", "Two triplets", "1,000"),
    ("straight", "Straight 1–6", "2,000"),
]
COMBO_LABELS = {k: label for k, label, _ in COMBOS}

THREE_OF_A_KIND = {1: 1000, 2: 200, 3: 300, 4: 400, 5: 500, 6: 600}
_KIND_KEYS = {3: "three_kind", 4: "four_kind", 5: "five_kind", 6: "six_kind"}


def n_of_a_kind(face: int, n: int) -> int:
    """Value of ``n`` (3-6) dice showing ``face``: doubles for every extra die."""
    return THREE_OF_A_KIND[face] * (2 ** (n - 3))


def _counts(dice: Iterable[int]) -> tuple[int, ...]:
    c = Counter(d for d in dice if 1 <= d <= 6)
    return tuple(c.get(f, 0) for f in range(1, 7))


@lru_cache(maxsize=None)
def _best(counts: tuple[int, ...]) -> tuple[int, tuple[str, ...]] | None:
    """Best (score, combos) using *every* die in ``counts``; None if impossible."""
    total = sum(counts)
    if total == 0:
        return (0, ())

    options: list[tuple[int, tuple[str, ...]]] = []

    # Six-dice combinations (only when exactly six dice are being scored).
    if total == 6:
        nonzero = sorted(c for c in counts if c)
        if counts == (1, 1, 1, 1, 1, 1):
            options.append((2000, ("straight",)))
        if nonzero == [2, 2, 2]:
            options.append((500, ("three_pairs",)))
        if nonzero == [3, 3]:
            options.append((1000, ("two_triples",)))
        if nonzero == [2, 4]:
            options.append((500, ("four_pair",)))

    # N of a kind (3..count) for each face, then score the rest.
    for i, c in enumerate(counts):
        for n in range(3, c + 1):
            rest = list(counts)
            rest[i] -= n
            sub = _best(tuple(rest))
            if sub is not None:
                options.append(
                    (n_of_a_kind(i + 1, n) + sub[0], (_KIND_KEYS[n],) + sub[1])
                )

    # Singles: 1s and 5s.
    for face, value, key in ((1, 100, "single_1"), (5, 50, "single_5")):
        if counts[face - 1] > 0:
            rest = list(counts)
            rest[face - 1] -= 1
            sub = _best(tuple(rest))
            if sub is not None:
                options.append((value + sub[0], (key,) + sub[1]))

    if not options:
        return None
    return max(options, key=lambda o: o[0])


def score_selection(dice: Iterable[int]) -> int | None:
    """Score for setting aside exactly ``dice``.

    Returns 0 for an empty selection and None if any die would not score.
    """
    result = _best(_counts(dice))
    return None if result is None else result[0]


def combos_for(dice: Iterable[int]) -> tuple[str, ...]:
    """The combination keys making up the best scoring of ``dice`` (may be empty)."""
    result = _best(_counts(dice))
    return () if result is None else tuple(dict.fromkeys(result[1]))


@lru_cache(maxsize=None)
def _best_subset(counts: tuple[int, ...]) -> tuple[int, tuple[int, ...]]:
    best_score, best_sub = 0, (0,) * 6
    for sub in product(*(range(c + 1) for c in counts)):
        res = _best(sub)
        if res is None:
            continue
        score = res[0]
        if score > best_score or (score == best_score and score > 0 and sum(sub) > sum(best_sub)):
            best_score, best_sub = score, sub
    return best_score, best_sub


@lru_cache(maxsize=None)
def _options(counts: tuple[int, ...]) -> tuple[tuple[int, ...], ...]:
    return tuple(
        sub for sub in product(*(range(c + 1) for c in counts))
        if any(sub) and _best(sub) is not None
    )


def _hold_for_counts(dice: list[int], available: list[bool], counts) -> list[bool]:
    """Hold dice matching per-face ``counts``, taking available dice left to right."""
    remaining = list(counts)
    hold = [False] * len(dice)
    for i, (d, ok) in enumerate(zip(dice, available)):
        if ok and 1 <= d <= 6 and remaining[d - 1] > 0:
            hold[i] = True
            remaining[d - 1] -= 1
    return hold


def scoring_options(dice: Iterable[int]) -> int:
    """How many different selections (by face) of ``dice`` would score."""
    return len(_options(_counts(dice)))


def only_option_hold(dice: list[int], available: list[bool]) -> list[bool] | None:
    """The dice to hold when a roll leaves no real choice, else None.

    * Exactly one scoring selection exists (e.g. a lone 1, or three pairs):
      hold it.
    * Every scoring selection uses the same number and there are three or more
      of it (e.g. four 2s, which could be held as three or four): hold them all.

    Anything mixing numbers (a 1 and a 5, three 2s plus a 1, a straight), or a
    pair of 1s or 5s, leaves the choice to the player.
    """
    values = [d for d, ok in zip(dice, available) if ok]
    counts = _counts(values)
    options = _options(counts)
    if not options:
        return None
    if len(options) == 1:
        return _hold_for_counts(dice, available, options[0])
    faces = {f for opt in options for f, c in enumerate(opt) if c}
    if len(faces) != 1:
        return None
    face = faces.pop()
    if counts[face] < 3:
        return None  # e.g. two 1s: hold one or both is the player's call
    everything = tuple(counts[f] if f == face else 0 for f in range(6))
    if everything not in options:
        return None
    return _hold_for_counts(dice, available, everything)


def triples_hold(dice: list[int], available: list[bool]) -> list[bool]:
    """Every available die whose number came up three or more times."""
    counts = _counts(d for d, ok in zip(dice, available) if ok)
    return [ok and 1 <= d <= 6 and counts[d - 1] >= 3 for d, ok in zip(dice, available)]


ONES_FIVES_MODES = ("all", "single", "none")


def ones_and_fives_hold(dice: list[int], available: list[bool], mode: str = "all") -> list[bool]:
    """1s and 5s to pre-select.

    ``"all"``: every available 1 and 5. ``"single"``: one die only, a 1 if
    there is one, otherwise a 5. ``"none"``: nothing.
    """
    if mode == "all":
        return [ok and d in (1, 5) for d, ok in zip(dice, available)]
    hold = [False] * len(dice)
    if mode == "single":
        for face in (1, 5):
            for i, (d, ok) in enumerate(zip(dice, available)):
                if ok and d == face:
                    hold[i] = True
                    return hold
    return hold


def best_hold(dice: list[int], available: list[bool]) -> list[bool]:
    """Which of the ``available`` dice to hold for the maximum score.

    Ties favour using more dice (keeps "hot dice" in play).
    """
    values = [d for d, ok in zip(dice, available) if ok]
    _, sub = _best_subset(_counts(values))
    return _hold_for_counts(dice, available, sub)


def max_score(dice: Iterable[int]) -> int:
    """Highest score obtainable from any subset of ``dice`` (0 means zilch)."""
    return _best_subset(_counts(dice))[0]


def is_zilch(dice: Iterable[int]) -> bool:
    return max_score(dice) == 0

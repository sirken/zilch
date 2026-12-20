# Zilch

The classic push-your-luck dice game, written in Python with SQLite stats.

Two interchangeable frontends share the same game logic:

- **Qt6 (PySide6)**: the primary UI.
- **wxPython**: native GTK look on Linux.

| Qt: multiplayer | wxPython: single player with the high-score par |
|---|---|
| ![Qt screenshot](screenshots/zilch-qt.png) | ![wxPython screenshot](screenshots/zilch-wx.png) |

---

## Setup

```bash
uv sync --all-extras      # both frontends + PyInstaller
uv sync --extra qt        # Qt only
uv sync --extra wx        # wx only
```

## Run (development)

```bash
uv run zilch              # Qt UI
uv run zilch-wx           # wxPython UI
```

## Build (AppImage)

```bash
./build.sh                # both  -> dist/Zilch-0.4.0-x86_64.AppImage, dist/Zilch-wx-0.4.0-x86_64.AppImage
./build.sh qt             # Qt only
./build.sh wx             # wx only
```

`build.sh` runs PyInstaller (one-dir bundles in `dist/zilch-qt/`, `dist/zilch-wx/`) and then
packages each bundle into an AppImage with `appimagetool`. That tool is downloaded into `tools/`
on first use.

### Data files

| Platform | Location |
|----------|----------|
| Linux    | `~/.local/share/zilch/` |
| macOS    | `~/Library/Application Support/zilch/` |
| Windows  | `%APPDATA%\zilch\` |

`zilch.db` (SQLite game history), `config.json` (options), and `savegame.json` (the game in
progress). The game in progress is saved after every action. If you quit partway through, it
picks up where you left off the next time you open Zilch.

---

## How to Play

Rules follow <https://officialgamerules.org/game-rules/zilch/>.

1. Roll six dice (`Space`).
2. Hold at least one scoring die:
   - `1`–`6` holds one more die showing that number each time you press it. With three 1s,
     `1` cycles through 1, 2, 3 held, and then back to none.
   - `Ctrl`+`1`–`6` holds every die showing that number. Press it again to release them.
   - `A` holds every scoring die. Press it again to release them all.
   - You can also click a single die to hold or release it.
   - If every die you just rolled can be held together (say a 1 and a 5 after setting four dice
     aside, or a straight), they're all held for you. This takes priority over the options below.
   - If a roll leaves no real choice, the dice are held for you. That means only one possible
     selection (a lone 1, three pairs), or three or more of a number that's the only one that can
     score (three or four 2s). Rolls with more than one scoring number, such as three 2s and a 1,
     or a pair of 1s or 5s, are left for you to choose. Turn this off in Options.
   - 1s and 5s can also be held for you after each roll (Options): **all** of them, a **single**
     one (a 1 if there is one, otherwise a 5), or **none** (the default).
   Dice that can't score are dimmed.
3. Either **roll** the remaining dice (`Space`), which sets the held dice aside, or **bank** your turn
   total (`Enter`). Below the buttons, the turn line shows the turn total plus your current
   selection. The line under it shows "Total if banked" (what your game score would become),
   or what to do next, or why you can't bank yet.
4. **Zilch:** if a roll has no scoring dice, you lose everything earned that turn.
5. **Hot dice:** if all six dice have been set aside, you roll all six again and keep building the
   turn total.
6. **Getting on the board**: your first banked turn must be worth at least 1,000 points. This rule
   is on by default for multiplayer, where you choose it on the player-names screen. It's off by
   default for single player, where you turn it on in Options.

The game ends in one of two ways, chosen in Options:

- **Rounds** (default): after a set number of rounds (10 by default), with one turn per player per
  round.
- **Points**: as soon as a player banks enough to reach the target (10,000 by default). Every other
  player then gets one last turn to beat that score. In single player the game ends when you reach
  the target, and the stats record how many rounds it took.

The highest score wins.

### Scoring

| Combination | Points |
|---|---|
| Single 1 | 100 |
| Single 5 | 50 |
| Three of a kind | face × 100 (three 1s = 1,000) |
| Four of a kind | 2 × three of a kind |
| Five of a kind | 2 × four of a kind |
| Six of a kind | 2 × five of a kind |
| Three pairs | 500 |
| Four of a kind + a pair | 500 |
| Two triplets | 1,000 |
| Straight 1–6 | 2,000 |

Below the player boxes, a small bar chart shows everyone's score, with names on the left.
The current player's unbanked turn total appears as a lighter segment. A full bar means:

- **Points games:** the target.
- **Rounds games, multiplayer:** the leader's score.
- **Rounds games, single player:** your high score for that game type, or 1,000 per round if you
  have no history yet.

In single player, an amber **High score** row is your par. It shows where your best game of this
type stood at the end of the turn you're playing, which is the score to match when you bank. It
appears from the very first turn. Games recorded before version 0.2.0 have no turn-by-turn record,
so for those the par grows evenly.

## Commentary

A box under the turn total keeps a running commentary of the last five things that happened,
newest at the bottom, with older lines fading out. Phrases are picked at random for:

- **Banked turns**, by size: 50–100, 150–300, 350–950, 1,000+, 2,000+, 3,000+, 4,000+ and 5,000+
- **Getting on the board** (when the 1,000-point rule is on)
- **Hot dice**, as they happen and when banked, counting how many in one turn
- **Zilches**, by how much was lost, after hot dice, and three or more in a row
- **The lead** (multiplayer): taking it, breaking a tie, or tying for it
- **Records**: the best turn ever, a Top 5 turn, a personal best turn, the biggest turn of the game
- **Single-player pace**: moving ahead of or behind your high-score game
- **The final round**, someone reaching the points target, and the result
- **Skunks** (multiplayer): anyone who finishes with zero points
- **High scores** at the end: a new #1, a Top 5 score, or a personal best for that game type

Records only count finished games. The commentary is saved with the game and comes back when you
resume.

## Game Summary

When a game ends, a summary table shows each player's stats for that game, with players as
columns in finishing order:

- Score, best turn, worst turn (lowest banked), average turn, and turns banked (e.g. "7 of 10")
- Total zilches, most zilches in a row, the biggest zilch loss, and points lost to zilches
- Total hot dice, the most hot dice in one turn, and rolls
- Multiplayer also shows place, rounds in the lead, rounds in last place, and the biggest lead.
  These are counted at the end of each round. Ties count for both lead and last place, and
  rounds where everyone is level count for neither.
- Multiplayer also shows who was **skunked**: anyone who finished the game with zero points.
  Single-player games can't be skunked.

In multiplayer, the best value in each row is highlighted. **New Game** starts another game with
the same players; **Close** (or `Enter`/`Esc`) leaves the finished game on screen.

Beat the previous best for a game type and you get a 🎉 **New high score!** message. That means
the highest score for rounds games, or the fewest rounds for points games.

When held dice can be scored several ways, the highest-scoring way is used. For example,
`2-2-2-2-3-3` scores 500 as four of a kind plus a pair, and `1-1-1-1-5-5` scores 2,100 as four 1s
plus two 5s. The scoring panel highlights the combinations in your current selection.

### Keyboard

| Key | Action |
|-----|--------|
| `1`–`6` | Hold one more die showing that number; cycles back to none |
| `Ctrl`+`1`–`6` | Hold / release every die showing that number (e.g. `Ctrl+5` toggles all 5s) |
| `A` | Hold all scoring dice / release all |
| `Space` | Roll / next turn after a zilch / new game when over |
| `Enter` | Bank / new game when over |
| `Ctrl+N` | New single player game |
| `Ctrl+M` | New multiplayer game |
| `O` | Options |
| `S` | Stats |
| `H` | Help |

## Modes

- **Single player** (default): uses the name from Options. If no name is set, you're asked for it
  when the game ends, and it's saved.
- **Multiplayer** (2–6 players, `Ctrl+M`): you're asked for player names, and Player 1 is
  pre-filled from Options. The same screen has the 1,000-point rule, checked by default.
  Each name box is a drop-down of everyone who has played before (most recent first), or you can
  type a new name, which is added to the list. **Manage Players…** deletes names from the list;
  their past games stay in the stats.

Starting a new game before the current one ends records it as **Abandoned** (if at least one
turn was played). Quitting doesn't: the game is saved and resumed next time.

New games roll automatically (Options → "Auto-roll when starting a new game"). That includes
`Ctrl+N`, `Ctrl+M`, the Game menu, `Space`/`Enter` after a game finishes, and the first game at
launch. A resumed game never rolls by itself.

## Options

| Option | Default |
|---|---|
| Auto-roll the next turn after banking | On |
| Auto-roll when starting a new game | On |
| Auto-select all dice when all are valid | On |
| Auto-select dice when only one option exists | On |
| Auto-select triples and above (e.g. 5 5 5 1 holds the three 5s) | On |
| 1s and 5s: auto-select all / a single 1 or 5 / none | None |
| 1,000 points required in one turn to get on the board (single player) | Off |
| Game ends after a number of rounds **or** at a points target | Rounds |
| Number of rounds | 10 |
| Points target | 10,000 |
| Player name | — |

## Stats

Scores are only comparable between games of the same kind, so the leaderboard is per game type.

- **Overall stats**, one row per player: games played, won, win % (of multiplayer games),
  abandoned, high score, best turn, average score, total points, zilches, times skunked, and
  last played. Abandoned games count toward games played, abandoned, and zilches only; skunks
  only count finished multiplayer games.
- **Top 5 for [game type]**: pick any type you've played, such as "10 rounds" or "First to 10,000".
  It defaults to your current settings.
  - Rounds games rank by **highest score**.
  - Points games rank by **fewest rounds** to reach the target, with ties going to the higher
    score. Players who didn't reach the target aren't ranked.
- **Top 5 turns**: the highest points banked in a single turn, across all games.
  These two tables sit side by side. Neither counts abandoned games.
- **Previous games**, newest first, with one row per player per game: date, player, score,
  result, mode, goal (e.g. "10 rounds" or "10,000 pts"), rounds played, best turn, zilches
- A filter box that searches every column
- Click any column header to sort

---

## Project Structure

```
src/zilch/
  scoring.py         Pure scoring (best partition, hold-all, zilch detection)
  game.py            Game state: turns, rounds, players, banking, hot dice
  presenter.py       Toolkit-neutral display text/state used by both UIs
  commentary.py      Running commentary: phrase banks and event handling
  config.py          JSON settings
  db.py              SQLite game history, leaderboards, player stats, player list
  savegame.py        Save / resume the game in progress
  texts.py           Help / rules text
  widgets_common.py  Die pip layout + colours

  main.py, widgets.py, options_dialog.py, players_dialog.py, stats_dialog.py,
  summary_dialog.py                                                             Qt
  wx_main.py, wx_widgets.py, wx_options_dialog.py, wx_players_dialog.py,
  wx_stats_dialog.py, wx_summary_dialog.py                                      wxPython

tests/test_rules.py   python -m unittest discover -s tests
build.sh              PyInstaller + AppImage
```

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
./build.sh                # both  -> dist/zilch-0.4.0-x86_64.AppImage, dist/zilch-wx-0.4.0-x86_64.AppImage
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

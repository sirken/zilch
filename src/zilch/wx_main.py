"""wxPython main window and entry point for Zilch.

A port of main.py (the Qt frontend). Game rules live in game.py/scoring.py and
all display text in presenter.py, shared unchanged by both frontends.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

import wx

from . import __version__, config as cfg_module, db, presenter, savegame, texts
from .commentary import Line, make_commentator
from .game import ZilchGame
from .scoring import COMBOS, NUM_DICE
from .wx_options_dialog import OptionsDialog
from .wx_players_dialog import PlayersDialog
from .wx_stats_dialog import StatsDialog
from .wx_summary_dialog import NEW_GAME, SummaryDialog
from .wx_widgets import (
    ColorButton, ComboCell, CommentaryBox, DieWidget, PlayerCard, ScoreChart,
)

BG = "#eef1f4"
DEFAULT_SOLO_NAME = "Player"


def _icon_path() -> Path:
    return Path(__file__).parent / "resources" / "icon.png"


class ZilchFrame(wx.Frame):
    def __init__(self):
        super().__init__(None, title="Zilch")
        self.SetBackgroundColour(wx.Colour(BG))
        if _icon_path().exists():
            icon = wx.Icon()
            icon.CopyFromBitmap(wx.Bitmap(str(_icon_path()), wx.BITMAP_TYPE_PNG))
            self.SetIcon(icon)

        self._cfg = cfg_module.load()
        self.game: ZilchGame | None = None
        self._solo_unnamed = False
        self._recorded = False

        self._animating = False
        self._anim_rolling: set[int] = set()
        self._anim_final: list[int] = []
        self._anim_caller: wx.CallLater | None = None
        self._anim_gen = 0

        self._build_ui()
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)
        self._resume_or_start()

    # -- UI construction -------------------------------------------------------------
    def _build_ui(self) -> None:
        menubar = wx.MenuBar()
        menu = wx.Menu()
        # Accelerators are handled in _on_char_hook; menu text just shows them.
        items = [
            ("New Single Player Game\tCtrl+N", self._start_single),
            ("New Multiplayer Game…\tCtrl+M", self._start_multi),
            None,
            ("Options\tO", self._show_options),
            ("Stats\tS", self._show_stats),
            ("Help\tH", self._show_help),
            None,
            ("Quit\tCtrl+Q", self.Close),
        ]
        for entry in items:
            if entry is None:
                menu.AppendSeparator()
                continue
            text, handler = entry
            item = menu.Append(wx.ID_ANY, text)
            self.Bind(wx.EVT_MENU, lambda e, h=handler: h(), item)
        menubar.Append(menu, "&Game")
        self.SetMenuBar(menubar)

        self.panel = wx.Panel(self)
        self.panel.SetBackgroundColour(wx.Colour(BG))
        root = wx.BoxSizer(wx.VERTICAL)

        self.players_row = wx.BoxSizer(wx.HORIZONTAL)
        self.player_cards: list[PlayerCard] = []
        self._best: dict | None = None
        self._high_scorers: set[int] = set()
        root.Add(self.players_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 16)

        self.score_chart = ScoreChart(self.panel)
        root.Add(self.score_chart, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 16)

        self.round_label = wx.StaticText(self.panel, style=wx.ALIGN_CENTER_HORIZONTAL | wx.ST_NO_AUTORESIZE)
        self.round_label.SetFont(wx.Font(wx.FontInfo(self.round_label.GetFont().GetPointSize() + 2).Bold()))
        self.round_label.SetForegroundColour(wx.Colour(presenter.TEXT_FG))
        root.Add(self.round_label, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 10)

        dice_row = wx.BoxSizer(wx.HORIZONTAL)
        dice_row.AddStretchSpacer()
        self.die_widgets: list[DieWidget] = []
        for i in range(NUM_DICE):
            die = DieWidget(self.panel)
            die.on_click = lambda idx=i: self._toggle_hold(idx)
            dice_row.Add(die, 0, wx.LEFT | wx.RIGHT, 5)
            self.die_widgets.append(die)
        dice_row.AddStretchSpacer()
        root.Add(dice_row, 0, wx.EXPAND | wx.TOP, 10)

        # Buttons, centred under the dice.
        action_row = wx.BoxSizer(wx.HORIZONTAL)
        action_row.AddStretchSpacer()
        self.bank_button = ColorButton(self.panel, "Bank  (Enter)", bg="#1565c0",
                                       hover_bg="#1976d2", press_bg="#0d47a1")
        self.bank_button.on_click = self._bank
        self.roll_button = ColorButton(self.panel, "Roll  (Space)", bg="#2e7d32",
                                       hover_bg="#388e3c", press_bg="#1b5e20")
        self.roll_button.on_click = self._on_space
        for b in (self.bank_button, self.roll_button):
            b.SetMinSize((200, 36))  # stable width when the label changes
        action_row.Add(self.bank_button, 0, wx.RIGHT, 10)
        action_row.Add(self.roll_button, 0)
        action_row.AddStretchSpacer()
        root.Add(action_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 16)

        # Turn total.
        self.turn_label = wx.StaticText(self.panel, style=wx.ALIGN_CENTER_HORIZONTAL | wx.ST_NO_AUTORESIZE)
        base = self.turn_label.GetFont()
        self.turn_label.SetFont(wx.Font(wx.FontInfo(base.GetPointSize() + 4).Bold()))
        self.turn_label.SetForegroundColour(wx.Colour(presenter.TOTAL_FG))
        root.Add(self.turn_label, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 12)
        # What to do next / total if banked.
        self.hint_label = wx.StaticText(self.panel, label=" ",
                                        style=wx.ALIGN_CENTER_HORIZONTAL | wx.ST_NO_AUTORESIZE)
        self.hint_label.SetFont(wx.Font(wx.FontInfo(base.GetPointSize() + 2).Bold()))
        self.hint_label.SetMinSize(self.hint_label.GetBestSize())  # no jumping
        root.Add(self.hint_label, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 2)

        # Running commentary.
        self.commentary_box = CommentaryBox(self.panel)
        root.Add(self.commentary_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 16)

        header = wx.StaticText(self.panel, label="Scoring")
        header.SetFont(header.GetFont().Bold())
        header.SetForegroundColour(wx.Colour(presenter.TEXT_FG))
        root.Add(header, 0, wx.LEFT | wx.RIGHT | wx.TOP, 16)

        grid = wx.GridBagSizer(vgap=6, hgap=12)
        self.combo_cells: dict[str, ComboCell] = {}
        half = (len(COMBOS) + 1) // 2
        for i, (key, label, value) in enumerate(COMBOS):
            cell = ComboCell(self.panel, label, value)
            grid.Add(cell, pos=(i % half, i // half), flag=wx.EXPAND)
            self.combo_cells[key] = cell
        grid.AddGrowableCol(0, 1)
        grid.AddGrowableCol(1, 1)
        root.Add(grid, 0, wx.EXPAND | wx.ALL, 16)

        self.panel.SetSizer(root)
        frame_sizer = wx.BoxSizer(wx.VERTICAL)
        frame_sizer.Add(self.panel, 1, wx.EXPAND)
        self.SetSizer(frame_sizer)
        self.SetMinClientSize((600, -1))

    def _rebuild_player_cards(self) -> None:
        for card in self.player_cards:
            card.Destroy()
        self.players_row.Clear()
        self.player_cards = []
        for i, _ in enumerate(self.game.players):
            card = PlayerCard(self.panel)
            self.players_row.Add(card, 1, wx.EXPAND | (wx.LEFT if i else 0), 8)
            self.player_cards.append(card)

    # -- game lifecycle ---------------------------------------------------------------
    def _begin(self, names: list[str], min_entry_on: bool) -> None:
        self._abandon_current()
        self._set_game(ZilchGame(names, **cfg_module.game_kwargs(self._cfg, min_entry_on)))
        if self._cfg.get("auto_roll_new_game", True):
            self._auto_roll_soon()

    def _abandon_current(self) -> None:
        """Record the game being replaced as abandoned, if it got anywhere."""
        g = self.game
        if g is not None and not g.is_over and not self._recorded and g.has_progress:
            db.record_game(**g.record_info(abandoned=True))
            self._recorded = True

    def _set_game(self, game: ZilchGame, lines: list[Line] | None = None) -> None:
        """Show ``game``. ``lines``: commentary to restore (a resumed game);
        without it the commentary announces a new game."""
        self._stop_animation()
        self.game = game
        self._recorded = False
        self._best = db.best_result(game.game_type)   # par line / high-score check
        self._high_scorers: set[int] = set()
        self._commentator = make_commentator(game, self._best, lines)
        self._rebuild_player_cards()
        self._refresh()
        self.Fit()

    def _resume_or_start(self) -> None:
        saved = savegame.load()
        if saved is None:
            self._start_single()
            return
        game, self._solo_unnamed = saved
        self._set_game(game, savegame.load_commentary()
                       or [Line("Welcome back! Picking up where you left off.")])

    def _autosave(self) -> None:
        if self.game.is_over:
            if self._recorded:
                savegame.clear()
        else:
            savegame.save(self.game, self._solo_unnamed, self._commentator.to_list())

    def _start_single(self) -> None:
        name = self._cfg.get("player_name", "").strip()
        self._solo_unnamed = not name
        self._begin([name or DEFAULT_SOLO_NAME], cfg_module.single_min_entry(self._cfg))

    def _start_multi(self) -> None:
        dlg = PlayersDialog(self, self._cfg.get("player_name", ""))
        ok = dlg.ShowModal() == wx.ID_OK
        names, min_entry_on = dlg.names(), dlg.min_entry()
        dlg.Destroy()
        if ok:
            self._solo_unnamed = False
            db.add_players(names)
            self._begin(names, min_entry_on)

    def _restart_same(self) -> None:
        if self.game and len(self.game.players) > 1:
            # Same players, same 1,000-point choice as the game just played.
            self._begin([p.name for p in self.game.players], self.game.min_entry > 0)
        else:
            self._start_single()

    # -- rendering ------------------------------------------------------------------------
    def _refresh(self) -> None:
        g = self.game
        for i, (die, v) in enumerate(zip(self.die_widgets, presenter.die_views(g))):
            if self._animating and i in self._anim_rolling:
                continue
            die.update_state(v.value, v.held, v.locked, v.zilched, v.dimmed)

        active = presenter.active_combos(g)
        for key, cell in self.combo_cells.items():
            cell.set_active(key in active)

        for p, card in zip(g.players, self.player_cards):
            note, current, winner = presenter.player_view(g, p, self._high_scorers)
            card.set_state(p.name, p.score, note, current, winner)
        self.score_chart.set_rows(presenter.chart_rows(g, self._best))

        self.round_label.SetLabel(presenter.round_text(g))
        self.turn_label.SetLabel(presenter.turn_text(g))
        hint, color = presenter.hint(g)
        self.hint_label.SetForegroundColour(wx.Colour(color))
        self.hint_label.SetLabel(hint)
        self.roll_button.set_label(presenter.roll_label(g))
        self.roll_button.set_enabled(not self._animating and presenter.roll_enabled(g))
        self.bank_button.set_enabled(not self._animating and g.can_bank)
        if not self._animating:  # let the dice land before saying what they did
            self._commentator.consume(g)
        self.commentary_box.set_lines(self._commentator.lines)
        self.panel.Layout()
        self._autosave()

    # -- roll animation ----------------------------------------------------------------------
    def _roll(self) -> None:
        if self._animating or not self.game.can_roll:
            return
        rolled = self.game.roll()
        if rolled:
            self._start_roll_animation(rolled)

    def _start_roll_animation(self, rolled: list[int]) -> None:
        self._animating = True
        self._anim_gen += 1
        gen = self._anim_gen
        self._anim_rolling = set(rolled)
        self._anim_final = list(self.game.dice)
        self._refresh()
        for n, idx in enumerate(sorted(rolled)):
            wx.CallLater((n + 1) * 90, self._settle_die, idx, gen)
        wx.CallLater(len(rolled) * 90 + 30, self._on_roll_animation_complete, gen)
        self._anim_tick()

    def _anim_tick(self) -> None:
        if not self._animating:
            return
        for i in self._anim_rolling:
            self.die_widgets[i].set_anim_value(random.randint(1, 6))
        self._anim_caller = wx.CallLater(40, self._anim_tick)

    def _settle_die(self, idx: int, gen: int) -> None:
        if not self._animating or gen != self._anim_gen:
            return
        self._anim_rolling.discard(idx)
        self.die_widgets[idx].update_state(self._anim_final[idx])

    def _on_roll_animation_complete(self, gen: int) -> None:
        if not self._animating or gen != self._anim_gen:
            return
        self._stop_animation()
        self.game.auto_select(
            only_option=self._cfg.get("auto_select_single", True),
            ones_and_fives=cfg_module.ones_fives_mode(self._cfg),
            all_valid=self._cfg.get("auto_select_all_valid", True),
            triples=self._cfg.get("auto_select_triples", True),
        )
        self._refresh()

    def _stop_animation(self) -> None:
        self._animating = False
        self._anim_rolling = set()
        if self._anim_caller is not None:
            if self._anim_caller.IsRunning():
                self._anim_caller.Stop()
            self._anim_caller = None

    # -- key handling ---------------------------------------------------------------------------
    def _on_char_hook(self, event: wx.KeyEvent) -> None:
        key = event.GetKeyCode()
        ctrl = event.ControlDown()
        if ctrl and key == ord("Q"):
            self.Close()
            return
        if self._animating:
            return  # swallow keys mid-roll
        if ctrl and key == ord("N"):
            self._start_single()
        elif ctrl and key == ord("M"):
            self._start_multi()
        elif (face := self._digit(key)) is not None:
            if ctrl:
                self._toggle_face(face)   # Ctrl+N: all dice showing N
            else:
                self._cycle_face(face)    # N: one more die showing N
        elif ctrl or event.AltDown():
            event.Skip()  # let Alt+G open the menu, etc.
        elif key == wx.WXK_SPACE:
            self._on_space()
        elif key in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            self._on_enter()
        elif key == ord("A"):
            self._hold_all()
        elif key == ord("S"):
            self._show_stats()
        elif key == ord("O"):
            self._show_options()
        elif key in (ord("H"), ord("?")):
            self._show_help()
        else:
            event.Skip()

    @staticmethod
    def _digit(key: int) -> int | None:
        """Face 1-6 for a number-row or keypad digit key, else None."""
        if ord("1") <= key <= ord("6"):
            return key - ord("1") + 1
        if wx.WXK_NUMPAD1 <= key <= wx.WXK_NUMPAD6:
            return key - wx.WXK_NUMPAD1 + 1
        return None

    # -- actions ------------------------------------------------------------------------------------
    def _on_space(self) -> None:
        if self._animating:
            return
        g = self.game
        if g.is_over:
            self._restart_same()
        elif g.phase == "zilch":
            g.end_zilch_turn()
            if g.is_over:
                self._refresh()
                self._handle_game_over()
            else:
                self._roll()
        else:
            self._roll()

    def _on_enter(self) -> None:
        g = self.game
        if g.is_over:
            self._restart_same()
        elif g.phase == "zilch":
            g.end_zilch_turn()
            self._refresh()
            if g.is_over:
                self._handle_game_over()
        else:
            self._bank()

    def _bank(self) -> None:
        if self._animating or self.game.bank() is None:
            return
        self._refresh()
        if self.game.is_over:
            self._handle_game_over()
        elif self._cfg.get("auto_roll_after_bank", True):
            self._auto_roll_soon()

    def _auto_roll_soon(self) -> None:
        """Roll shortly, unless a different game has started by then."""
        game = self.game
        wx.CallLater(400, lambda: self.game is game and self._roll())

    def _toggle_hold(self, index: int) -> None:
        if not self._animating and self.game.toggle_hold(index):
            self._refresh()

    def _cycle_face(self, face: int) -> None:
        if not self._animating and self.game.cycle_face(face):
            self._refresh()

    def _toggle_face(self, face: int) -> None:
        if not self._animating and self.game.toggle_face(face):
            self._refresh()

    def _hold_all(self) -> None:
        if not self._animating and self.game.hold_all():
            self._refresh()

    def _ask_name(self, score: int) -> str:
        dlg = wx.TextEntryDialog(self, f"Final score: {score:,}\n\nYour name:", "Game Over")
        ok = dlg.ShowModal() == wx.ID_OK
        name = dlg.GetValue().strip() if ok else ""
        dlg.Destroy()
        return name

    def _handle_game_over(self) -> None:
        if self._recorded:
            return
        g = self.game
        if len(g.players) == 1 and self._solo_unnamed:
            name = self._ask_name(g.player.score)
            if name:
                g.player.name = name
                self._cfg["player_name"] = name
                cfg_module.save(self._cfg)
                self._solo_unnamed = False
        self._high_scorers = {
            i for i, p in enumerate(g.players)
            if db.beats(self._best, g.game_type, p.score, g.rounds_played)
        }
        self._commentator.consume(g)  # the final turn first
        self._commentator.game_over(g)
        db.record_game(**g.record_info())
        self._recorded = True
        self._refresh()
        dlg = SummaryDialog(self, presenter.summary_table(g, self._high_scorers))
        result = dlg.ShowModal()
        dlg.Destroy()
        if result == NEW_GAME and self.game is g:
            self._restart_same()

    # -- dialogs ------------------------------------------------------------------------------------
    def _show_options(self) -> None:
        dlg = OptionsDialog(self, self._cfg)
        if dlg.ShowModal() == wx.ID_OK and dlg.result is not None:
            self._cfg = dlg.result
            cfg_module.save(self._cfg)
            g = self.game
            if g and len(g.players) == 1 and not self._recorded and self._cfg["player_name"]:
                g.player.name = self._cfg["player_name"]
                self._solo_unnamed = False
                self._refresh()
        dlg.Destroy()

    def _show_stats(self) -> None:
        dlg = StatsDialog(self, cfg_module.game_type(self._cfg))
        dlg.ShowModal()
        dlg.Destroy()

    def _show_help(self) -> None:
        dlg = wx.Dialog(self, title="How to Play", style=wx.DEFAULT_DIALOG_STYLE)
        dlg.SetBackgroundColour(wx.Colour("#ffffff"))
        outer = wx.BoxSizer(wx.VERTICAL)
        base = dlg.GetFont().GetPointSize()

        def heading(text: str) -> None:
            h = wx.StaticText(dlg, label=text)
            h.SetFont(wx.Font(wx.FontInfo(base + 2).Bold()))
            outer.Add(h, 0, wx.LEFT | wx.RIGHT | wx.TOP, 16)

        def table(rows, mono_first: bool) -> None:
            grid = wx.FlexGridSizer(cols=2, vgap=5, hgap=14)
            mono = wx.Font(wx.FontInfo(base).Family(wx.FONTFAMILY_TELETYPE))
            for a, b in rows:
                la = wx.StaticText(dlg, label=f" {a} " if mono_first else a)
                lb = wx.StaticText(dlg, label=b)
                if mono_first:
                    la.SetFont(mono)
                    la.SetBackgroundColour(wx.Colour("#e8e8e8"))
                else:
                    lb.SetFont(lb.GetFont().Bold())
                grid.Add(la, 0)
                grid.Add(lb, 0, wx.ALIGN_RIGHT if not mono_first else 0)
            outer.Add(grid, 0, wx.LEFT | wx.RIGHT | wx.TOP, 16)

        heading(f"Zilch {__version__}")
        rules = wx.StaticText(dlg, label=texts.RULES)
        rules.Wrap(440)
        rules.SetForegroundColour(wx.Colour("#444444"))
        outer.Add(rules, 0, wx.LEFT | wx.RIGHT | wx.TOP, 16)
        heading("Scoring")
        table(texts.SCORING_ROWS, mono_first=False)
        heading("Keyboard")
        table(texts.KEY_ROWS, mono_first=True)

        close_btn = wx.Button(dlg, wx.ID_CLOSE, "Close")
        close_btn.SetDefault()
        outer.Add(close_btn, 0, wx.ALIGN_CENTER | wx.ALL, 16)
        dlg.SetSizerAndFit(outer)
        dlg.SetEscapeId(wx.ID_CLOSE)
        close_btn.Bind(wx.EVT_BUTTON, lambda e: dlg.EndModal(wx.ID_CLOSE))
        dlg.CentreOnParent()
        dlg.ShowModal()
        dlg.Destroy()


def main() -> int:
    db.init_db()
    app = wx.App()
    app.SetAppName("zilch")
    frame = ZilchFrame()
    frame.Show()
    app.MainLoop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

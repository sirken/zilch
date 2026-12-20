"""Qt6 (PySide6) main window and entry point for Zilch."""

from __future__ import annotations

import random
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QMainWindow,
    QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from . import __version__, config as cfg_module, db, presenter, savegame, texts
from .commentary import Line, make_commentator
from .game import ZilchGame
from .options_dialog import OptionsDialog
from .players_dialog import PlayersDialog
from .scoring import COMBOS, NUM_DICE
from .stats_dialog import StatsDialog
from .summary_dialog import NEW_GAME, SummaryDialog
from .widgets import CommentaryBox, ComboCell, DieWidget, PlayerCard, ScoreChart

DEFAULT_SOLO_NAME = "Player"


def _icon_path() -> Path:
    return Path(__file__).parent / "resources" / "icon.svg"


def _button_style(bg: str, hover: str, press: str) -> str:
    return f"""
        QPushButton {{
            font-size: 14px; font-weight: bold; padding: 6px 22px;
            background-color: {bg}; color: white; border: none; border-radius: 8px;
        }}
        QPushButton:hover   {{ background-color: {hover}; }}
        QPushButton:pressed {{ background-color: {press}; }}
        QPushButton:disabled {{ background-color: #90a4ae; }}
    """


class ZilchWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Zilch")
        self.setWindowIcon(QIcon(str(_icon_path())))
        self._cfg = cfg_module.load()
        self.game: ZilchGame | None = None
        self._solo_unnamed = False   # single player game started without a saved name
        self._recorded = False

        self._animating = False
        self._anim_rolling: set[int] = set()
        self._anim_final: list[int] = []
        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._on_anim_tick)

        self._build_ui()
        self._resume_or_start()

    # -- UI construction ---------------------------------------------------------
    def _build_ui(self) -> None:
        game_menu = self.menuBar().addMenu("Game")

        def add(text, shortcut, slot):
            act = QAction(text, self)
            if shortcut:
                act.setShortcut(QKeySequence(shortcut))
            act.triggered.connect(slot)
            game_menu.addAction(act)
            return act

        add("New Single Player Game", "Ctrl+N", self._start_single)
        add("New Multiplayer Game…", "Ctrl+M", self._start_multi)
        game_menu.addSeparator()
        add("Options", "O", self._show_options)
        add("Stats", "S", self._show_stats)
        add("Help", "H", self._show_help)
        game_menu.addSeparator()
        add("Quit", "Ctrl+Q", self.close)

        alt_g = QShortcut(QKeySequence("Alt+G"), self)

        def _open_game_menu() -> None:
            bar = self.menuBar()
            rect = bar.actionGeometry(game_menu.menuAction())
            game_menu.popup(bar.mapToGlobal(rect.bottomLeft()))

        alt_g.activated.connect(_open_game_menu)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(10)

        # Players.
        self.players_row = QHBoxLayout()
        self.players_row.setSpacing(8)
        self.player_cards: list[PlayerCard] = []
        self._best: dict | None = None
        self._high_scorers: set[int] = set()
        root.addLayout(self.players_row)

        self.score_chart = ScoreChart()
        root.addWidget(self.score_chart)

        self.round_label = QLabel()
        self.round_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.round_label.setStyleSheet("color: #37474f; font-size: 16px; font-weight: bold;")
        root.addWidget(self.round_label)

        # Dice.
        dice_row = QHBoxLayout()
        dice_row.setSpacing(10)
        dice_row.addStretch()
        self.die_widgets: list[DieWidget] = []
        for i in range(NUM_DICE):
            die = DieWidget()
            die.on_click = lambda idx=i: self._toggle_hold(idx)
            dice_row.addWidget(die)
            self.die_widgets.append(die)
        dice_row.addStretch()
        root.addLayout(dice_row)

        # Buttons, centred under the dice.
        action_row = QHBoxLayout()
        action_row.setSpacing(10)
        action_row.addStretch()
        self.bank_button = QPushButton("Bank  (Enter)")
        self.bank_button.setStyleSheet(_button_style("#1565c0", "#1976d2", "#0d47a1"))
        self.bank_button.clicked.connect(self._bank)
        self.roll_button = QPushButton("Roll  (Space)")
        self.roll_button.setStyleSheet(_button_style("#2e7d32", "#388e3c", "#1b5e20"))
        self.roll_button.clicked.connect(self._on_space)
        for b in (self.bank_button, self.roll_button):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setMinimumWidth(200)  # stable width when the label changes
            action_row.addWidget(b)
        action_row.addStretch()
        root.addLayout(action_row)

        # Turn total.
        self.turn_label = QLabel()
        self.turn_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.turn_label.setStyleSheet("font-size: 18px; font-weight: bold; color: #1a237e;")
        root.addWidget(self.turn_label)
        # What to do next / total if banked.
        self.hint_label = QLabel(" ")
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint_label.setStyleSheet("font-size: 15px; font-weight: bold;")
        self.hint_label.setMinimumHeight(self.hint_label.sizeHint().height())  # no jumping
        root.addWidget(self.hint_label)

        # Running commentary.
        self.commentary_box = CommentaryBox()
        root.addSpacing(4)
        root.addWidget(self.commentary_box)

        # Scoring reference.
        header = QLabel("Scoring")
        header.setStyleSheet("font-weight: bold; color: #37474f;")
        root.addWidget(header)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        self.combo_cells: dict[str, ComboCell] = {}
        half = (len(COMBOS) + 1) // 2
        for i, (key, label, value) in enumerate(COMBOS):
            cell = ComboCell(label, value)
            grid.addWidget(cell, i % half, i // half)
            self.combo_cells[key] = cell
        root.addLayout(grid)

        self.setMinimumWidth(560)

    def _rebuild_player_cards(self) -> None:
        while self.players_row.count():
            widget = self.players_row.takeAt(0).widget()
            if widget is not None:
                widget.setParent(None)  # hide now; deleteLater is deferred
                widget.deleteLater()
        self.player_cards = []
        for _ in self.game.players:
            card = PlayerCard()
            self.players_row.addWidget(card)
            self.player_cards.append(card)

    # -- game lifecycle -------------------------------------------------------------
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
        dlg = PlayersDialog(self._cfg.get("player_name", ""), self)
        if dlg.exec():
            self._solo_unnamed = False
            db.add_players(dlg.names())
            self._begin(dlg.names(), dlg.min_entry())

    def _restart_same(self) -> None:
        if self.game and len(self.game.players) > 1:
            # Same players, same 1,000-point choice as the game just played.
            self._begin([p.name for p in self.game.players], self.game.min_entry > 0)
        else:
            self._start_single()

    # -- rendering ------------------------------------------------------------------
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

        self.round_label.setText(presenter.round_text(g))
        self.turn_label.setText(presenter.turn_text(g))
        hint, color = presenter.hint(g)
        self.hint_label.setText(hint)
        self.hint_label.setStyleSheet(f"font-size: 15px; font-weight: bold; color: {color};")
        self.roll_button.setText(presenter.roll_label(g))
        self.roll_button.setEnabled(not self._animating and presenter.roll_enabled(g))
        self.bank_button.setEnabled(not self._animating and g.can_bank)
        if not self._animating:  # let the dice land before saying what they did
            self._commentator.consume(g)
        self.commentary_box.set_lines(self._commentator.lines)
        self._autosave()

    # -- roll animation ---------------------------------------------------------------
    def _roll(self) -> None:
        if self._animating or not self.game.can_roll:
            return
        rolled = self.game.roll()
        if rolled:
            self._start_roll_animation(rolled)

    def _start_roll_animation(self, rolled: list[int]) -> None:
        self._animating = True
        self._anim_rolling = set(rolled)
        self._anim_final = list(self.game.dice)
        self._refresh()
        for n, idx in enumerate(sorted(rolled)):
            QTimer.singleShot((n + 1) * 90, lambda i=idx: self._settle_die(i))
        QTimer.singleShot(len(rolled) * 90 + 30, self._on_roll_animation_complete)
        self._anim_timer.start(40)

    def _on_anim_tick(self) -> None:
        for i in self._anim_rolling:
            self.die_widgets[i].set_anim_value(random.randint(1, 6))

    def _settle_die(self, idx: int) -> None:
        if not self._animating:
            return
        self._anim_rolling.discard(idx)
        self.die_widgets[idx].update_state(self._anim_final[idx])

    def _on_roll_animation_complete(self) -> None:
        if not self._animating:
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
        self._anim_timer.stop()
        self._animating = False
        self._anim_rolling = set()

    # -- key handling ---------------------------------------------------------------------
    def keyPressEvent(self, event):  # noqa: N802
        if self._animating:
            event.accept()
            return
        key = event.key()
        ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        face = key - Qt.Key.Key_1 + 1 if Qt.Key.Key_1 <= key <= Qt.Key.Key_6 else None
        if face is not None and ctrl:
            self._toggle_face(face)      # Ctrl+N: all dice showing N
        elif face is not None:
            self._cycle_face(face)       # N: one more die showing N
        elif ctrl:
            super().keyPressEvent(event)
            return
        elif key == Qt.Key.Key_Space:
            self._on_space()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._on_enter()
        elif key == Qt.Key.Key_A:
            self._hold_all()
        elif key == Qt.Key.Key_Question:
            self._show_help()
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    # -- actions ----------------------------------------------------------------------------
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
        QTimer.singleShot(400, lambda: self.game is game and self._roll())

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

    def _handle_game_over(self) -> None:
        if self._recorded:
            return
        g = self.game
        if len(g.players) == 1 and self._solo_unnamed:
            name, ok = QInputDialog.getText(
                self, "Game Over",
                f"Final score: {g.player.score:,}\n\nYour name:",
            )
            name = name.strip()
            if ok and name:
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

        dlg = SummaryDialog(presenter.summary_table(g, self._high_scorers), self)
        if dlg.exec() == NEW_GAME and self.game is g:
            self._restart_same()

    # -- dialogs ----------------------------------------------------------------------------
    def _show_options(self) -> None:
        dlg = OptionsDialog(self._cfg, self)
        if dlg.exec():
            self._cfg = dlg.settings
            cfg_module.save(self._cfg)
            g = self.game
            # Rename the solo player right away if a name was just set.
            if g and len(g.players) == 1 and not self._recorded and self._cfg["player_name"]:
                g.player.name = self._cfg["player_name"]
                self._solo_unnamed = False
                self._refresh()

    def _show_stats(self) -> None:
        StatsDialog(cfg_module.game_type(self._cfg), self).exec()

    def _show_help(self) -> None:
        def k(text: str) -> str:
            return (
                '<span style="background:#e8e8e8;border:1px solid #999;'
                f'font-family:monospace;">&nbsp;{text}&nbsp;</span>'
            )

        keys = "".join(
            f"<tr><td>{k(key)}</td><td>&nbsp;&nbsp;{desc}</td></tr>"
            for key, desc in texts.KEY_ROWS
        )
        scoring = "".join(
            f"<tr><td>{label}</td><td align='right'>&nbsp;&nbsp;<b>{value}</b></td></tr>"
            for label, value in texts.SCORING_ROWS
        )
        rules = texts.RULES.replace("\n\n", "<br><br>")
        html = (
            f"<h3>Zilch {__version__}</h3>"
            f"<p>{rules}</p>"
            f"<b>Scoring</b><table cellspacing='3'>{scoring}</table><br>"
            f"<b>Keyboard</b><table cellspacing='4'>{keys}</table>"
        )
        dlg = QMessageBox(self)
        dlg.setWindowTitle("How to Play")
        dlg.setTextFormat(Qt.TextFormat.RichText)
        dlg.setText(html)
        dlg.exec()


def main() -> int:
    db.init_db()
    app = QApplication(sys.argv)
    app.setApplicationName("Zilch")
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("zilch")
    app.setWindowIcon(QIcon(str(_icon_path())))
    window = ZilchWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

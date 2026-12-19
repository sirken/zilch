"""Qt options dialog."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QDialog, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QRadioButton, QSpinBox, QVBoxLayout,
)

from . import config


class OptionsDialog(QDialog):
    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Options")
        self.setMinimumWidth(380)
        self._settings = dict(settings)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        gameplay = QGroupBox("Gameplay")
        gl = QVBoxLayout(gameplay)
        self._auto_roll = QCheckBox("Auto-roll the next turn after banking")
        self._auto_roll.setChecked(bool(self._settings.get("auto_roll_after_bank", True)))
        gl.addWidget(self._auto_roll)
        self._auto_roll_new = QCheckBox("Auto-roll when starting a new game")
        self._auto_roll_new.setChecked(bool(self._settings.get("auto_roll_new_game", True)))
        gl.addWidget(self._auto_roll_new)
        self._auto_all_valid = QCheckBox("Auto-select all dice when all are valid")
        self._auto_all_valid.setChecked(bool(self._settings.get("auto_select_all_valid", True)))
        gl.addWidget(self._auto_all_valid)
        self._auto_select = QCheckBox("Auto-select dice when only one option exists")
        self._auto_select.setChecked(bool(self._settings.get("auto_select_single", True)))
        gl.addWidget(self._auto_select)
        self._auto_triples = QCheckBox("Auto-select triples and above")
        self._auto_triples.setChecked(bool(self._settings.get("auto_select_triples", True)))
        gl.addWidget(self._auto_triples)
        # 1s and 5s: one choice of three.
        self._ones_fives_group = QButtonGroup(self)
        self._ones_fives: dict[str, QRadioButton] = {}
        current = config.ones_fives_mode(self._settings)
        for mode, label in [
            ("all", "Auto-select all 5s and 1s"),
            ("single", "Auto-select a single 1 or single 5"),
            ("none", "Do not auto-select 1s and 5s"),
        ]:
            rb = QRadioButton(label)
            rb.setChecked(mode == current)
            self._ones_fives_group.addButton(rb)
            self._ones_fives[mode] = rb
            gl.addWidget(rb)
        layout.addWidget(gameplay)

        rules = QGroupBox("Rules")
        rl = QFormLayout(rules)
        self._min_entry = QCheckBox("1,000 points required in one turn to get on the board")
        self._min_entry.setChecked(config.single_min_entry(self._settings))
        rl.addRow(self._min_entry)

        end = QGridLayout()
        self._by_rounds = QRadioButton("End after a number of rounds:")
        self._by_points = QRadioButton("End after number of points:")
        group = QButtonGroup(self)
        group.addButton(self._by_rounds)
        group.addButton(self._by_points)
        self._rounds = QSpinBox()
        self._rounds.setRange(config.MIN_ROUNDS, config.MAX_ROUNDS)
        self._rounds.setValue(config.rounds(self._settings))
        self._rounds.setSuffix(" rounds")
        self._target = QSpinBox()
        self._target.setRange(config.MIN_TARGET, config.MAX_TARGET)
        self._target.setSingleStep(config.TARGET_STEP)
        self._target.setGroupSeparatorShown(True)
        self._target.setValue(config.target_points(self._settings))
        self._target.setSuffix(" pts")
        end.addWidget(self._by_rounds, 0, 0)
        end.addWidget(self._rounds, 0, 1)
        end.addWidget(self._by_points, 1, 0)
        end.addWidget(self._target, 1, 1)
        rl.addRow(end)
        (self._by_points if config.end_mode(self._settings) == "points"
         else self._by_rounds).setChecked(True)
        self._by_rounds.toggled.connect(self._sync_end_mode)
        self._sync_end_mode()
        note = QLabel("Rule changes take effect in the next game.")
        note.setStyleSheet("color: #78909c; font-size: 11px;")
        rl.addRow(note)
        layout.addWidget(rules)

        player = QGroupBox("Player")
        pl = QHBoxLayout(player)
        pl.addWidget(QLabel("Name:"))
        self._name = QLineEdit(self._settings.get("player_name", ""))
        self._name.setPlaceholderText("Asked for at the end of your first game")
        pl.addWidget(self._name)
        layout.addWidget(player)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        cancel.clicked.connect(self.reject)
        save = QPushButton("Save")
        save.setDefault(True)
        save.clicked.connect(self._save)
        btn_row.addWidget(cancel)
        btn_row.addWidget(save)
        layout.addLayout(btn_row)

    def _sync_end_mode(self) -> None:
        self._rounds.setEnabled(self._by_rounds.isChecked())
        self._target.setEnabled(self._by_points.isChecked())

    def _save(self) -> None:
        self._settings["auto_roll_after_bank"] = self._auto_roll.isChecked()
        self._settings["auto_roll_new_game"] = self._auto_roll_new.isChecked()
        self._settings["auto_select_single"] = self._auto_select.isChecked()
        self._settings["auto_select_all_valid"] = self._auto_all_valid.isChecked()
        self._settings["auto_select_triples"] = self._auto_triples.isChecked()
        self._settings["auto_select_ones_fives"] = next(
            mode for mode, rb in self._ones_fives.items() if rb.isChecked()
        )
        self._settings["single_min_entry"] = self._min_entry.isChecked()
        self._settings["end_mode"] = "points" if self._by_points.isChecked() else "rounds"
        self._settings["rounds"] = self._rounds.value()
        self._settings["target_points"] = self._target.value()
        self._settings["player_name"] = self._name.text().strip()
        self.accept()

    @property
    def settings(self) -> dict:
        return self._settings

"""Qt options dialog."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QSpinBox, QVBoxLayout,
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

        rules = QGroupBox("Rules")
        rl = QFormLayout(rules)
        self._min_entry = QCheckBox("Need 1,000 points in one turn to get on the board")
        self._min_entry.setChecked(bool(self._settings.get("min_entry_enabled", True)))
        rl.addRow(self._min_entry)
        self._rounds = QSpinBox()
        self._rounds.setRange(config.MIN_ROUNDS, config.MAX_ROUNDS)
        self._rounds.setValue(config.rounds(self._settings))
        rl.addRow("Number of rounds:", self._rounds)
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

    def _save(self) -> None:
        self._settings["min_entry_enabled"] = self._min_entry.isChecked()
        self._settings["rounds"] = self._rounds.value()
        self._settings["player_name"] = self._name.text().strip()
        self.accept()

    @property
    def settings(self) -> dict:
        return self._settings

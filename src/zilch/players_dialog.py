"""Qt dialog for setting up a multiplayer game."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QSpinBox,
    QVBoxLayout,
)

from .players_common import MAX_PLAYERS, MIN_PLAYERS


class PlayersDialog(QDialog):
    def __init__(self, first_name: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("New Multiplayer Game")
        self.setMinimumWidth(340)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self._count = QSpinBox()
        self._count.setRange(MIN_PLAYERS, MAX_PLAYERS)
        self._count.setValue(2)
        self._count.valueChanged.connect(self._update_rows)
        form.addRow("Players:", self._count)

        self._labels: list[QLabel] = []
        self._edits: list[QLineEdit] = []
        for i in range(MAX_PLAYERS):
            edit = QLineEdit(first_name if i == 0 else "")
            edit.setPlaceholderText(f"Player {i + 1}")
            label = QLabel(f"Player {i + 1}:")
            form.addRow(label, edit)
            self._labels.append(label)
            self._edits.append(edit)
        layout.addLayout(form)

        self._min_entry = QCheckBox("Need 1,000 points in one turn to get on the board")
        self._min_entry.setChecked(True)
        layout.addWidget(self._min_entry)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Start")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._update_rows()
        # Jump straight to the first empty name.
        for edit in self._edits:
            if not edit.text():
                edit.setFocus()
                break

    def _update_rows(self) -> None:
        n = self._count.value()
        for i, (label, edit) in enumerate(zip(self._labels, self._edits)):
            label.setVisible(i < n)
            edit.setVisible(i < n)
        self.adjustSize()

    def min_entry(self) -> bool:
        return self._min_entry.isChecked()

    def names(self) -> list[str]:
        n = self._count.value()
        return [e.text().strip() or f"Player {i + 1}" for i, e in enumerate(self._edits[:n])]

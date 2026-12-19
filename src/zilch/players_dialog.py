"""Qt dialogs for setting up a multiplayer game and managing the player list."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QLabel, QListWidget, QMessageBox, QPushButton, QSpinBox, QVBoxLayout,
)

from . import db
from .players_common import MAX_PLAYERS, MIN_PLAYERS, duplicate_name


class PlayersDialog(QDialog):
    def __init__(self, first_name: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("New Multiplayer Game")
        self.setMinimumWidth(360)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self._count = QSpinBox()
        self._count.setRange(MIN_PLAYERS, MAX_PLAYERS)
        self._count.setValue(2)
        self._count.valueChanged.connect(self._update_rows)
        form.addRow("Players:", self._count)

        self._labels: list[QLabel] = []
        self._edits: list[QComboBox] = []
        for i in range(MAX_PLAYERS):
            edit = QComboBox()
            edit.setEditable(True)
            edit.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            edit.lineEdit().setPlaceholderText(f"Player {i + 1}")
            label = QLabel(f"Player {i + 1}:")
            form.addRow(label, edit)
            self._labels.append(label)
            self._edits.append(edit)
        self._fill_names()
        if first_name:
            self._edits[0].setCurrentText(first_name)
        layout.addLayout(form)

        manage = QPushButton("Manage Players…")
        manage.setAutoDefault(False)
        manage.clicked.connect(self._manage)
        manage_row = QHBoxLayout()
        manage_row.addStretch()
        manage_row.addWidget(manage)
        layout.addLayout(manage_row)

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
            if not edit.currentText():
                edit.setFocus()
                break

    def _fill_names(self) -> None:
        """(Re)load the drop-downs from the player pool, keeping typed names."""
        pool = db.player_names()
        for edit in self._edits:
            text = edit.currentText()
            edit.blockSignals(True)
            edit.clear()
            edit.addItems(pool)
            edit.setCurrentIndex(-1)
            edit.setCurrentText(text)
            edit.blockSignals(False)

    def _manage(self) -> None:
        ManagePlayersDialog(self).exec()
        self._fill_names()

    def _update_rows(self) -> None:
        n = self._count.value()
        for i, (label, edit) in enumerate(zip(self._labels, self._edits)):
            label.setVisible(i < n)
            edit.setVisible(i < n)
        self.adjustSize()

    def accept(self) -> None:
        dup = duplicate_name(self.names())
        if dup:
            QMessageBox.warning(self, "Duplicate Name",
                                f"“{dup}” is entered more than once.")
            return
        super().accept()

    def min_entry(self) -> bool:
        return self._min_entry.isChecked()

    def names(self) -> list[str]:
        n = self._count.value()
        return [e.currentText().strip() or f"Player {i + 1}"
                for i, e in enumerate(self._edits[:n])]


class ManagePlayersDialog(QDialog):
    """List of remembered player names with a Delete button."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Manage Players")
        self.resize(320, 360)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Names offered when setting up a multiplayer game.\n"
                                "Deleting a name keeps its games in the stats."))
        self._list = QListWidget()
        self._list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._list.itemSelectionChanged.connect(self._update_buttons)
        layout.addWidget(self._list, 1)

        row = QHBoxLayout()
        self._delete = QPushButton("Delete")
        self._delete.setAutoDefault(False)
        self._delete.clicked.connect(self._delete_selected)
        row.addWidget(self._delete)
        row.addStretch()
        close = QPushButton("Close")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        row.addWidget(close)
        layout.addLayout(row)
        self._load()

    def _load(self) -> None:
        self._list.clear()
        self._list.addItems(db.player_names())
        self._update_buttons()

    def _update_buttons(self) -> None:
        self._delete.setEnabled(bool(self._list.selectedItems()))

    def _delete_selected(self) -> None:
        names = [item.text() for item in self._list.selectedItems()]
        if not names:
            return
        what = f"“{names[0]}”" if len(names) == 1 else f"{len(names)} players"
        reply = QMessageBox.question(
            self, "Delete Players", f"Remove {what} from the player list?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            for name in names:
                db.delete_player(name)
            self._load()

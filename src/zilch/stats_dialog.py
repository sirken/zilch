"""Qt stats dialog: per-player totals, top scores and a filterable game history."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from . import db

_SORT_ROLE = Qt.ItemDataRole.UserRole


class _Item(QTableWidgetItem):
    """Table item that sorts by its raw value (numbers numerically)."""

    def __lt__(self, other):  # noqa: D105
        a, b = self.data(_SORT_ROLE), other.data(_SORT_ROLE)
        if a is None or b is None:
            return super().__lt__(other)
        return a < b


def _make_table(columns, stretch_name: bool = True) -> QTableWidget:
    t = QTableWidget(0, len(columns))
    t.setHorizontalHeaderLabels([h for _, h, _ in columns])
    t.verticalHeader().setVisible(False)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setAlternatingRowColors(True)
    t.setSortingEnabled(True)
    hdr = t.horizontalHeader()
    hdr.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    if not stretch_name:  # wide tables: keep names whole, pad the last column
        hdr.setStretchLastSection(True)
        return t
    for i, (key, _, _) in enumerate(columns):
        if key == "name":
            hdr.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
    return t


def _fill(table: QTableWidget, columns, rows: list[dict]) -> None:
    table.setSortingEnabled(False)
    table.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, (key, _, numeric) in enumerate(columns):
            value = row.get(key, "")
            item = _Item(db.cell_text(key, value))
            item.setData(_SORT_ROLE, value)
            if numeric:
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            table.setItem(r, c, item)
    table.setSortingEnabled(True)


class StatsDialog(QDialog):
    def __init__(self, default_type: db.GameType | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Stats")
        self.resize(1010, 860)
        self._default_type = default_type
        layout = QVBoxLayout(self)

        def heading(text: str) -> QLabel:
            lbl = QLabel(text)
            lbl.setStyleSheet("font-weight: bold; color: #37474f;")
            return lbl

        def five_row_height(t: QTableWidget) -> int:
            return (t.horizontalHeader().sizeHint().height()
                    + 5 * t.verticalHeader().defaultSectionSize() + 4)

        # Row 1: totals for every player.
        layout.addWidget(heading("Overall Stats"))
        self.players_table = _make_table(db.PLAYER_COLUMNS, stretch_name=False)
        self.players_table.setFixedHeight(five_row_height(self.players_table))
        layout.addWidget(self.players_table)

        # Row 2: leaderboard for one kind of game, beside the best turns.
        boards = QHBoxLayout()
        left = QVBoxLayout()
        top_row = QHBoxLayout()
        top_row.addWidget(heading("Top 5 for"))
        self.type_combo = QComboBox()
        self.type_combo.currentIndexChanged.connect(self._load_leaderboard)
        top_row.addWidget(self.type_combo, 1)
        left.addLayout(top_row)
        self.top_table = _make_table(db.TOP_COLUMNS)
        self.top_table.setFixedHeight(five_row_height(self.top_table))
        left.addWidget(self.top_table)
        boards.addLayout(left, 1)

        right = QVBoxLayout()
        turns_heading = heading("Top 5 Turns")
        # Line the table up with the leaderboard (whose heading row has a combo).
        turns_heading.setMinimumHeight(self.type_combo.sizeHint().height())
        right.addWidget(turns_heading)
        self.turns_table = _make_table(db.TURN_COLUMNS)
        self.turns_table.setFixedHeight(five_row_height(self.turns_table))
        right.addWidget(self.turns_table)
        boards.addLayout(right, 1)
        layout.addLayout(boards)

        # Row 3: every result.

        hist_row = QHBoxLayout()
        hist_row.addWidget(heading("Previous Games"))
        hist_row.addStretch()
        self.count_label = QLabel()
        self.count_label.setStyleSheet("color: #78909c;")
        hist_row.addWidget(self.count_label)
        layout.addLayout(hist_row)

        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("Filter by any column…")
        self.filter_edit.setClearButtonEnabled(True)
        self.filter_edit.textChanged.connect(self._apply_filter)
        layout.addWidget(self.filter_edit)

        self.hist_table = _make_table(db.RESULT_COLUMNS)
        layout.addWidget(self.hist_table, 1)

        btn_row = QHBoxLayout()
        clear_btn = QPushButton("Clear Stats")
        clear_btn.setAutoDefault(False)
        clear_btn.clicked.connect(self._clear)
        btn_row.addWidget(clear_btn)
        btn_row.addStretch()
        close_btn = QPushButton("Close")
        close_btn.setDefault(True)
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        self._load()
        self.filter_edit.setFocus()

    def _load(self) -> None:
        # Game types: everything played, plus the current settings' type.
        types = db.game_types()
        if self._default_type and self._default_type not in types:
            types.append(self._default_type)
        self.type_combo.blockSignals(True)
        self.type_combo.clear()
        for t in types:
            self.type_combo.addItem(db.leaderboard_label(t), t)
        if self._default_type in types:
            self.type_combo.setCurrentIndex(types.index(self._default_type))
        self.type_combo.blockSignals(False)
        self._load_leaderboard()

        _fill(self.players_table, db.PLAYER_COLUMNS, db.player_stats())
        self.players_table.sortItems(1, Qt.SortOrder.DescendingOrder)  # most games first

        _fill(self.turns_table, db.TURN_COLUMNS, db.top_turns(5))
        self.turns_table.sortItems(0, Qt.SortOrder.AscendingOrder)

        self._rows = db.all_results()
        _fill(self.hist_table, db.RESULT_COLUMNS, self._rows)
        # Newest first by default.
        self.hist_table.sortItems(0, Qt.SortOrder.DescendingOrder)
        self._apply_filter()

    def _load_leaderboard(self) -> None:
        game_type = self.type_combo.currentData()
        rows = db.leaderboard(tuple(game_type)) if game_type else []
        _fill(self.top_table, db.TOP_COLUMNS, rows)
        self.top_table.sortItems(0, Qt.SortOrder.AscendingOrder)

    def _apply_filter(self) -> None:
        needle = self.filter_edit.text().strip().lower()
        shown = 0
        for r in range(self.hist_table.rowCount()):
            match = not needle or any(
                needle in self.hist_table.item(r, c).text().lower()
                or needle in str(self.hist_table.item(r, c).data(_SORT_ROLE)).lower()
                for c in range(self.hist_table.columnCount())
            )
            self.hist_table.setRowHidden(r, not match)
            shown += match
        total = self.hist_table.rowCount()
        self.count_label.setText(f"{shown} of {total}" if needle else f"{total} results")

    def _clear(self) -> None:
        reply = QMessageBox.question(
            self, "Clear Stats", "Delete all saved games and scores?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            db.clear_stats()
            self._load()

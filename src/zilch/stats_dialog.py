"""Qt stats dialog: top scores and a filterable, sortable game history."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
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


def _make_table(columns) -> QTableWidget:
    t = QTableWidget(0, len(columns))
    t.setHorizontalHeaderLabels([h for _, h, _ in columns])
    t.verticalHeader().setVisible(False)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setAlternatingRowColors(True)
    t.setSortingEnabled(True)
    hdr = t.horizontalHeader()
    hdr.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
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
            item = _Item(f"{value:,}" if numeric and key not in ("rank", "rounds") else str(value))
            item.setData(_SORT_ROLE, value)
            if numeric:
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            table.setItem(r, c, item)
    table.setSortingEnabled(True)


class StatsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Stats")
        self.resize(720, 620)
        layout = QVBoxLayout(self)

        title = QLabel("Top 5 Scores")
        title.setStyleSheet("font-weight: bold; color: #37474f;")
        layout.addWidget(title)
        self.top_table = _make_table(db.TOP_COLUMNS)
        self.top_table.setFixedHeight(
            self.top_table.horizontalHeader().sizeHint().height()
            + 5 * self.top_table.verticalHeader().defaultSectionSize() + 4
        )
        layout.addWidget(self.top_table)

        hist_row = QHBoxLayout()
        hist_title = QLabel("Previous Games")
        hist_title.setStyleSheet("font-weight: bold; color: #37474f;")
        hist_row.addWidget(hist_title)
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
        _fill(self.top_table, db.TOP_COLUMNS, db.top_scores(5))
        self.top_table.sortItems(0, Qt.SortOrder.AscendingOrder)
        self._rows = db.all_results()
        _fill(self.hist_table, db.RESULT_COLUMNS, self._rows)
        # Newest first by default.
        self.hist_table.sortItems(0, Qt.SortOrder.DescendingOrder)
        self._apply_filter()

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

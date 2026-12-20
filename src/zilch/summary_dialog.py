"""Qt end-of-game summary: per-player stats for the game just played."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from . import presenter
from .widgets_common import SUMMARY_BEST_BG, SUMMARY_BEST_FG

NEW_GAME = 2  # exec() result when "New Game" is pressed


class SummaryDialog(QDialog):
    def __init__(self, table: presenter.SummaryTable, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Game Over")
        layout = QVBoxLayout(self)

        heading = QLabel(table.heading)
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {presenter.TOTAL_FG};")
        layout.addWidget(heading)

        grid = QTableWidget(len(table.rows), len(table.columns))
        grid.setHorizontalHeaderLabels(table.columns)
        grid.setVerticalHeaderLabels([r.label for r in table.rows])
        grid.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        grid.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        grid.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        grid.setAlternatingRowColors(True)
        grid.verticalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        bold = QFont(grid.font())
        bold.setBold(True)
        for r, row in enumerate(table.rows):
            for c, text in enumerate(row.cells):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if c in row.best:
                    item.setBackground(QBrush(QColor(SUMMARY_BEST_BG)))
                    item.setForeground(QBrush(QColor(SUMMARY_BEST_FG)))
                    item.setFont(bold)
                grid.setItem(r, c, item)
        hdr = grid.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hdr.setMinimumSectionSize(90)
        grid.resizeColumnsToContents()
        grid.resizeRowsToContents()
        # Show the whole table without scrolling.
        width = grid.verticalHeader().sizeHint().width() + sum(
            grid.columnWidth(c) for c in range(grid.columnCount())) + 4
        height = hdr.sizeHint().height() + sum(
            grid.rowHeight(r) for r in range(grid.rowCount())) + 4
        grid.setFixedSize(width, height)
        grid.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        grid.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(grid, 0, Qt.AlignmentFlag.AlignHCenter)

        buttons = QHBoxLayout()
        new_game = QPushButton("New Game")
        new_game.setAutoDefault(False)
        new_game.clicked.connect(lambda: self.done(NEW_GAME))
        buttons.addWidget(new_game)
        buttons.addStretch()
        close = QPushButton("Close")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        close.setFocus()

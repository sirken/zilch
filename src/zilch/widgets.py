"""Custom Qt widgets: dice, combo reference cells, and player cards."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from .widgets_common import (
    BAR_FILL, BAR_HEIGHT, BAR_PAR, BAR_PENDING, BAR_TRACK, CHART_LABEL_FG, CHART_ROW_HEIGHT,
    CHART_VALUE_SAMPLE, COMMENTARY_BG, COMMENTARY_BORDER, COMMENTARY_LINE_HEIGHT,
    COMMENTARY_LINES, PIPS, commentary_color, die_colors,
)


class DieWidget(QFrame):
    """A single die — pips, held/locked/zilch state, mouse-clickable."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.value = 0
        self.held = self.locked = self.zilched = self.dimmed = False
        self._anim_value: int | None = None
        self.on_click: Callable[[], None] | None = None
        self.setFixedSize(72, 72)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def update_state(self, value: int, held=False, locked=False, zilched=False, dimmed=False) -> None:
        self.value, self.held, self.locked = value, held, locked
        self.zilched, self.dimmed = zilched, dimmed
        self._anim_value = None
        self.update()

    def set_anim_value(self, v: int) -> None:
        self._anim_value = v
        self.update()

    def mousePressEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.on_click:
            self.on_click()

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(2, 2, self.width() - 4, self.height() - 4)
        rolling = self._anim_value is not None
        value = self._anim_value if rolling else self.value

        if value == 0 and not rolling:
            # Empty slot (before the first roll of a turn).
            p.setPen(QPen(QColor("#b0bec5"), 2, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect, 12, 12)
            return

        if rolling:
            face, pip, border, bw = die_colors(False, False, False, False)
        else:
            face, pip, border, bw = die_colors(self.held, self.locked, self.zilched, self.dimmed)
        p.setPen(QPen(QColor(border), bw))
        p.setBrush(QBrush(QColor(face)))
        p.drawRoundedRect(rect, 12, 12)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(pip)))
        r = self.width() * 0.09
        for fx, fy in PIPS.get(value, []):
            cx = rect.left() + fx * rect.width()
            cy = rect.top() + fy * rect.height()
            p.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))


class ScoreChart(QWidget):
    """Horizontal bar chart: name | bar | score, one row per entry."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows: list = []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        font = self.font()
        font.setPixelSize(12)
        self.setFont(font)

    def set_rows(self, rows: list) -> None:
        self._rows = rows
        self.setFixedHeight(max(1, len(rows)) * CHART_ROW_HEIGHT)
        self.update()

    def paintEvent(self, event):  # noqa: N802
        if not self._rows:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bold = QFont(self.font())
        bold.setBold(True)
        fm, bfm = QFontMetrics(self.font()), QFontMetrics(bold)
        label_w = max(bfm.horizontalAdvance(r.label) for r in self._rows) + 10
        value_w = max(bfm.horizontalAdvance(v) for v in
                      [CHART_VALUE_SAMPLE] + [r.value for r in self._rows]) + 10
        bar_x, bar_w = label_w, max(10, self.width() - label_w - value_w)
        for i, row in enumerate(self._rows):
            top = i * CHART_ROW_HEIGHT
            text_rect = QRectF(0, top, label_w - 8, CHART_ROW_HEIGHT)
            font = bold if row.kind != "player" else self.font()
            p.setFont(font)
            p.setPen(QColor(CHART_LABEL_FG[row.kind]))
            p.drawText(text_rect, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, row.label)
            p.drawText(QRectF(bar_x + bar_w + 8, top, value_w, CHART_ROW_HEIGHT),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, row.value)

            y = top + (CHART_ROW_HEIGHT - BAR_HEIGHT) / 2
            full = QRectF(bar_x, y, bar_w, BAR_HEIGHT)
            r = BAR_HEIGHT / 2
            fill = BAR_PAR if row.kind == "par" else BAR_FILL
            p.setPen(Qt.PenStyle.NoPen)
            p.setClipping(False)
            p.setBrush(QColor(BAR_TRACK))
            p.drawRoundedRect(full, r, r)
            for frac, color in ((row.banked + row.pending, BAR_PENDING), (row.banked, fill)):
                if frac > 0:
                    p.setClipRect(QRectF(bar_x, y, bar_w * frac, BAR_HEIGHT))
                    p.setBrush(QColor(color))
                    p.drawRoundedRect(full, r, r)
            p.setClipping(False)


class ComboCell(QFrame):
    """One row of the scoring reference; lights up when it's part of the selection."""

    def __init__(self, label: str, value: str, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        self.name_label = QLabel(label)
        self.value_label = QLabel(value)
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.name_label)
        layout.addStretch()
        layout.addWidget(self.value_label)
        self.active = None
        self.set_active(False)

    def set_active(self, active: bool) -> None:
        if active == self.active:
            return
        self.active = active
        if active:
            bg, border, fg, val = "#ffe082", "#ff8f00", "#3e2723", "#5d4037"
        else:
            bg, border, fg, val = "#ffffff", "#cfd8dc", "#212121", "#78909c"
        self.setStyleSheet(
            f"ComboCell {{ background: {bg}; border: 2px solid {border}; border-radius: 6px; }}"
        )
        self.name_label.setStyleSheet(f"color: {fg};" + (" font-weight: bold;" if active else ""))
        self.value_label.setStyleSheet(f"color: {val}; font-weight: bold;")


class PlayerCard(QFrame):
    """Name + score for one player; the current player is highlighted."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(0)
        self.name_label = QLabel()
        self.score_label = QLabel()
        self.note_label = QLabel()
        for lbl in (self.name_label, self.score_label, self.note_label):
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(lbl)

    def set_state(self, name: str, score: int, note: str, current: bool, winner: bool = False) -> None:
        self.name_label.setText(name)
        self.score_label.setText(f"{score:,}")
        self.note_label.setText(note)
        if winner:
            bg, border, fg, sub = "#ffe082", "#ff8f00", "#3e2723", "#5d4037"
        elif current:
            bg, border, fg, sub = "#1565c0", "#0d47a1", "#ffffff", "#bbdefb"
        else:
            bg, border, fg, sub = "#ffffff", "#cfd8dc", "#212121", "#78909c"
        self.setStyleSheet(
            f"PlayerCard {{ background: {bg}; border: 2px solid {border}; border-radius: 6px; }}"
        )
        self.name_label.setStyleSheet(f"color: {fg}; font-weight: bold;")
        self.score_label.setStyleSheet(f"color: {fg}; font-size: 20px; font-weight: bold;")
        self.note_label.setStyleSheet(f"color: {sub}; font-size: 11px;")


class CommentaryBox(QFrame):
    """The last few commentary lines, newest at the bottom, older ones faded."""

    PAD = 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lines: list = []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(COMMENTARY_LINES * COMMENTARY_LINE_HEIGHT + 2 * self.PAD)
        font = self.font()
        font.setPixelSize(13)
        self.setFont(font)

    def set_lines(self, lines: list) -> None:
        """``lines``: objects with ``text`` and ``kind`` (see commentary.Line)."""
        self._lines = list(lines)[-COMMENTARY_LINES:]
        self.update()

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(COMMENTARY_BORDER), 1))
        p.setBrush(QColor(COMMENTARY_BG))
        p.drawRoundedRect(rect, 6, 6)
        bold = QFont(self.font())
        bold.setBold(True)
        n = len(self._lines)
        width = self.width() - 2 * self.PAD
        for i, line in enumerate(self._lines):
            age = n - 1 - i
            font = bold if age == 0 else self.font()
            p.setFont(font)
            p.setPen(QColor(*commentary_color(line.kind, age, n)))
            row = COMMENTARY_LINES - n + i      # newest line sits on the bottom row
            top = self.PAD + row * COMMENTARY_LINE_HEIGHT
            text = QFontMetrics(font).elidedText(line.text, Qt.TextElideMode.ElideRight, width)
            p.drawText(QRectF(self.PAD, top, width, COMMENTARY_LINE_HEIGHT),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)

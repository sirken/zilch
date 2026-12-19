"""Custom wxPython widgets — wx analogues of widgets.py, same palette."""

from __future__ import annotations

from typing import Callable

import wx

from .widgets_common import (
    BAR_FILL, BAR_HEIGHT, BAR_PAR, BAR_PENDING, BAR_TRACK, CHART_LABEL_FG, CHART_ROW_HEIGHT,
    CHART_VALUE_SAMPLE, COMMENTARY_BG, COMMENTARY_BORDER, COMMENTARY_LINE_HEIGHT,
    COMMENTARY_LINES, PIPS, commentary_color, die_colors,
)


def _paint_bg(window: wx.Window) -> wx.AutoBufferedPaintDC:
    dc = wx.AutoBufferedPaintDC(window)
    dc.SetBackground(wx.Brush(window.GetParent().GetBackgroundColour()))
    dc.Clear()
    return dc


class DieWidget(wx.Panel):
    SIZE = 72

    def __init__(self, parent: wx.Window):
        super().__init__(parent, size=(self.SIZE, self.SIZE), style=wx.NO_BORDER)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.SetMinSize((self.SIZE, self.SIZE))
        self.face_value = 0
        self.held = self.locked = self.zilched = self.dimmed = False
        self._anim_value: int | None = None
        self.on_click: Callable[[], None] | None = None
        self.SetCursor(wx.Cursor(wx.CURSOR_HAND))
        self.Bind(wx.EVT_PAINT, self._on_paint)
        self.Bind(wx.EVT_LEFT_DOWN, lambda e: self.on_click and self.on_click())
        self.Bind(wx.EVT_ERASE_BACKGROUND, lambda e: None)

    def update_state(self, value: int, held=False, locked=False, zilched=False, dimmed=False) -> None:
        self.face_value, self.held, self.locked = value, held, locked
        self.zilched, self.dimmed = zilched, dimmed
        self._anim_value = None
        self.Refresh()

    def set_anim_value(self, v: int) -> None:
        self._anim_value = v
        self.Refresh()

    def _on_paint(self, event: wx.PaintEvent) -> None:
        dc = _paint_bg(self)
        gc = wx.GraphicsContext.Create(dc)
        w, h = self.GetSize()
        pad = 2
        rolling = self._anim_value is not None
        value = self._anim_value if rolling else self.face_value
        if value == 0 and not rolling:
            pen = wx.Pen(wx.Colour("#b0bec5"), 2, wx.PENSTYLE_SHORT_DASH)
            gc.SetPen(pen)
            gc.SetBrush(wx.TRANSPARENT_BRUSH)
            gc.DrawRoundedRectangle(pad, pad, w - 2 * pad, h - 2 * pad, 12)
            return
        if rolling:
            face, pip, border, bw = die_colors(False, False, False, False)
        else:
            face, pip, border, bw = die_colors(self.held, self.locked, self.zilched, self.dimmed)
        gc.SetBrush(wx.Brush(wx.Colour(face)))
        gc.SetPen(wx.Pen(wx.Colour(border), bw))
        gc.DrawRoundedRectangle(pad, pad, w - 2 * pad, h - 2 * pad, 12)
        gc.SetBrush(wx.Brush(wx.Colour(pip)))
        gc.SetPen(wx.TRANSPARENT_PEN)
        r = w * 0.09
        for fx, fy in PIPS.get(value, []):
            cx = pad + fx * (w - 2 * pad)
            cy = pad + fy * (h - 2 * pad)
            gc.DrawEllipse(cx - r, cy - r, r * 2, r * 2)


class ScoreChart(wx.Panel):
    """Horizontal bar chart: name | bar | score, one row per entry."""

    def __init__(self, parent: wx.Window):
        super().__init__(parent, style=wx.NO_BORDER)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self._rows: list = []
        self._font = wx.Font(wx.FontInfo(max(7, self.GetFont().GetPointSize() - 1)))
        self.Bind(wx.EVT_PAINT, self._on_paint)
        self.Bind(wx.EVT_ERASE_BACKGROUND, lambda e: None)
        self.Bind(wx.EVT_SIZE, lambda e: (self.Refresh(), e.Skip()))

    def set_rows(self, rows: list) -> None:
        self._rows = rows
        h = max(1, len(rows)) * CHART_ROW_HEIGHT
        if self.GetMinSize().height != h:
            self.SetMinSize((-1, h))
            self.GetParent().Layout()
        self.Refresh()

    def _on_paint(self, event: wx.PaintEvent) -> None:
        dc = _paint_bg(self)
        if not self._rows:
            return
        gc = wx.GraphicsContext.Create(dc)
        bold = self._font.Bold()
        w, _ = self.GetSize()

        def text_w(text: str) -> float:
            gc.SetFont(bold, wx.BLACK)
            return gc.GetFullTextExtent(text)[0]

        label_w = max(text_w(r.label) for r in self._rows) + 10
        value_w = max(text_w(v) for v in [CHART_VALUE_SAMPLE] + [r.value for r in self._rows]) + 10
        bar_x, bar_w = label_w, max(10, w - label_w - value_w)
        for i, row in enumerate(self._rows):
            top = i * CHART_ROW_HEIGHT
            font = bold if row.kind != "player" else self._font
            gc.SetFont(font, wx.Colour(CHART_LABEL_FG[row.kind]))
            tw, th, _, _ = gc.GetFullTextExtent(row.label)
            ty = top + (CHART_ROW_HEIGHT - th) / 2
            gc.DrawText(row.label, label_w - 8 - tw, ty)
            gc.DrawText(row.value, bar_x + bar_w + 8, ty)

            y = top + (CHART_ROW_HEIGHT - BAR_HEIGHT) / 2
            r = BAR_HEIGHT / 2
            fill = BAR_PAR if row.kind == "par" else BAR_FILL
            gc.SetPen(wx.TRANSPARENT_PEN)
            gc.SetBrush(wx.Brush(wx.Colour(BAR_TRACK)))
            gc.DrawRoundedRectangle(bar_x, y, bar_w, BAR_HEIGHT, r)
            for frac, color in ((row.banked + row.pending, BAR_PENDING), (row.banked, fill)):
                if frac > 0:
                    gc.ResetClip()
                    gc.Clip(bar_x, y, bar_w * frac, BAR_HEIGHT)
                    gc.SetBrush(wx.Brush(wx.Colour(color)))
                    gc.DrawRoundedRectangle(bar_x, y, bar_w, BAR_HEIGHT, r)
            gc.ResetClip()


class _Card(wx.Panel):
    """Rounded, filled panel whose child labels share its fill colour."""

    def __init__(self, parent: wx.Window):
        super().__init__(parent, style=wx.NO_BORDER)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self._fill = wx.Colour("#ffffff")
        self._border = wx.Colour("#cfd8dc")
        self._labels: list[wx.StaticText] = []
        self.Bind(wx.EVT_PAINT, self._on_paint)
        self.Bind(wx.EVT_ERASE_BACKGROUND, lambda e: None)

    def _set_colors(self, bg: str, border: str) -> None:
        self._fill = wx.Colour(bg)
        self._border = wx.Colour(border)
        for lbl in self._labels:
            lbl.SetBackgroundColour(self._fill)
        self.Refresh()

    def _on_paint(self, event: wx.PaintEvent) -> None:
        dc = _paint_bg(self)
        gc = wx.GraphicsContext.Create(dc)
        w, h = self.GetSize()
        gc.SetBrush(wx.Brush(self._fill))
        gc.SetPen(wx.Pen(self._border, 2))
        gc.DrawRoundedRectangle(1, 1, w - 2, h - 2, 6)


class ComboCell(_Card):
    def __init__(self, parent: wx.Window, label: str, value: str):
        super().__init__(parent)
        self.name_label = wx.StaticText(self, label=label)
        self.value_label = wx.StaticText(self, label=value)
        self.value_label.SetFont(self.value_label.GetFont().Bold())
        self._labels = [self.name_label, self.value_label]
        sizer = wx.BoxSizer(wx.HORIZONTAL)
        sizer.Add(self.name_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 7)
        sizer.AddStretchSpacer()
        sizer.Add(self.value_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 7)
        self.SetSizer(sizer)
        self._normal_font = self.name_label.GetFont()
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
        self.name_label.SetFont(self._normal_font.Bold() if active else self._normal_font)
        self.name_label.SetForegroundColour(wx.Colour(fg))
        self.value_label.SetForegroundColour(wx.Colour(val))
        self._set_colors(bg, border)
        self.Layout()


class PlayerCard(_Card):
    def __init__(self, parent: wx.Window):
        super().__init__(parent)
        self.name_label = wx.StaticText(self, style=wx.ALIGN_CENTER_HORIZONTAL | wx.ST_NO_AUTORESIZE)
        self.score_label = wx.StaticText(self, style=wx.ALIGN_CENTER_HORIZONTAL | wx.ST_NO_AUTORESIZE)
        self.note_label = wx.StaticText(self, style=wx.ALIGN_CENTER_HORIZONTAL | wx.ST_NO_AUTORESIZE)
        base = self.name_label.GetFont()
        self.name_label.SetFont(base.Bold())
        self.score_label.SetFont(wx.Font(wx.FontInfo(base.GetPointSize() + 6).Bold()))
        self.note_label.SetFont(wx.Font(wx.FontInfo(max(7, base.GetPointSize() - 1))))
        self._labels = [self.name_label, self.score_label, self.note_label]
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(self.name_label, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 6)
        sizer.Add(self.score_label, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)
        sizer.Add(self.note_label, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        self.SetSizer(sizer)

    def set_state(self, name: str, score: int, note: str, current: bool, winner: bool = False) -> None:
        self.name_label.SetLabel(name)
        self.score_label.SetLabel(f"{score:,}")
        self.note_label.SetLabel(note)
        if winner:
            bg, border, fg, sub = "#ffe082", "#ff8f00", "#3e2723", "#5d4037"
        elif current:
            bg, border, fg, sub = "#1565c0", "#0d47a1", "#ffffff", "#bbdefb"
        else:
            bg, border, fg, sub = "#ffffff", "#cfd8dc", "#212121", "#78909c"
        self.name_label.SetForegroundColour(wx.Colour(fg))
        self.score_label.SetForegroundColour(wx.Colour(fg))
        self.note_label.SetForegroundColour(wx.Colour(sub))
        self._set_colors(bg, border)


class ColorButton(wx.Panel):
    """Custom-painted button with hover/pressed/disabled colours (wx.Button
    doesn't honour background colours reliably across GTK themes)."""

    def __init__(self, parent: wx.Window, label: str, *, bg: str, hover_bg: str,
                 press_bg: str, disabled_bg: str = "#90a4ae", fg: str = "#ffffff"):
        super().__init__(parent, style=wx.NO_BORDER)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.SetMinSize((170, 36))
        self._label = label
        self._colors = (bg, hover_bg, press_bg, disabled_bg)
        self._fg = fg
        self._enabled = True
        self._hover = self._pressed = False
        self.on_click: Callable[[], None] | None = None
        self.SetCursor(wx.Cursor(wx.CURSOR_HAND))
        self.Bind(wx.EVT_PAINT, self._on_paint)
        self.Bind(wx.EVT_ERASE_BACKGROUND, lambda e: None)
        self.Bind(wx.EVT_LEFT_DOWN, self._on_down)
        self.Bind(wx.EVT_LEFT_UP, self._on_up)
        self.Bind(wx.EVT_ENTER_WINDOW, lambda e: self._set_hover(True))
        self.Bind(wx.EVT_LEAVE_WINDOW, lambda e: self._set_hover(False))

    def set_label(self, label: str) -> None:
        if label != self._label:
            self._label = label
            self.Refresh()

    def set_enabled(self, enabled: bool) -> None:
        if enabled == self._enabled:
            return
        self._enabled = enabled
        self._pressed = False
        self.SetCursor(wx.Cursor(wx.CURSOR_HAND if enabled else wx.CURSOR_ARROW))
        self.Refresh()

    def _set_hover(self, hover: bool) -> None:
        self._hover = hover
        if not hover:
            self._pressed = False
        self.Refresh()

    def _on_paint(self, event: wx.PaintEvent) -> None:
        dc = _paint_bg(self)
        gc = wx.GraphicsContext.Create(dc)
        w, h = self.GetSize()
        bg, hover, press, disabled = self._colors
        color = disabled if not self._enabled else press if self._pressed else hover if self._hover else bg
        gc.SetBrush(wx.Brush(wx.Colour(color)))
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.DrawRoundedRectangle(0, 0, w, h, 8)
        gc.SetFont(self.GetFont().Bold(), wx.Colour(self._fg))
        tw, th, _, _ = gc.GetFullTextExtent(self._label)
        gc.DrawText(self._label, (w - tw) / 2, (h - th) / 2)

    def _on_down(self, event: wx.MouseEvent) -> None:
        if self._enabled:
            self._pressed = True
            self.Refresh()

    def _on_up(self, event: wx.MouseEvent) -> None:
        was = self._pressed
        self._pressed = False
        self.Refresh()
        if self._enabled and was and self.on_click:
            self.on_click()


class CommentaryBox(wx.Panel):
    """The last few commentary lines, newest at the bottom, older ones faded."""

    PAD = 8

    def __init__(self, parent: wx.Window):
        super().__init__(parent, style=wx.NO_BORDER)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self._lines: list = []
        self.SetMinSize((-1, COMMENTARY_LINES * COMMENTARY_LINE_HEIGHT + 2 * self.PAD))
        self.Bind(wx.EVT_PAINT, self._on_paint)
        self.Bind(wx.EVT_ERASE_BACKGROUND, lambda e: None)
        self.Bind(wx.EVT_SIZE, lambda e: (self.Refresh(), e.Skip()))

    def set_lines(self, lines: list) -> None:
        """``lines``: objects with ``text`` and ``kind`` (see commentary.Line)."""
        self._lines = list(lines)[-COMMENTARY_LINES:]
        self.Refresh()

    def _on_paint(self, event: wx.PaintEvent) -> None:
        dc = _paint_bg(self)
        w, h = self.GetSize()
        gc = wx.GraphicsContext.Create(dc)
        gc.SetPen(wx.Pen(wx.Colour(COMMENTARY_BORDER), 1))
        gc.SetBrush(wx.Brush(wx.Colour(COMMENTARY_BG)))
        gc.DrawRoundedRectangle(0.5, 0.5, w - 1, h - 1, 6)
        base = self.GetFont()
        n = len(self._lines)
        width = w - 2 * self.PAD
        for i, line in enumerate(self._lines):
            age = n - 1 - i
            font = base.Bold() if age == 0 else base
            gc.SetFont(font, wx.Colour(*commentary_color(line.kind, age, n)))
            dc.SetFont(font)
            text = wx.Control.Ellipsize(line.text, dc, wx.ELLIPSIZE_END, width)
            row = COMMENTARY_LINES - n + i      # newest line sits on the bottom row
            _, th, _, _ = gc.GetFullTextExtent(text or " ")
            top = self.PAD + row * COMMENTARY_LINE_HEIGHT + (COMMENTARY_LINE_HEIGHT - th) / 2
            gc.DrawText(text, self.PAD, top)

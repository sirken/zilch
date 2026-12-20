"""wxPython end-of-game summary: per-player stats for the game just played."""

from __future__ import annotations

import wx
import wx.grid

from . import presenter
from .widgets_common import SUMMARY_BEST_BG, SUMMARY_BEST_FG

NEW_GAME = wx.ID_HIGHEST + 1  # ShowModal() result when "New Game" is pressed


class SummaryDialog(wx.Dialog):
    def __init__(self, parent: wx.Window, table: presenter.SummaryTable):
        super().__init__(parent, title="Game Over", style=wx.DEFAULT_DIALOG_STYLE)
        outer = wx.BoxSizer(wx.VERTICAL)

        heading = wx.StaticText(self, label=table.heading, style=wx.ALIGN_CENTER_HORIZONTAL)
        # Theme text colour: readable in light and dark themes.
        heading.SetFont(wx.Font(wx.FontInfo(heading.GetFont().GetPointSize() + 3).Bold()))
        outer.Add(heading, 0, wx.EXPAND | wx.ALL, 12)

        grid = wx.grid.Grid(self)
        grid.CreateGrid(len(table.rows), len(table.columns))
        grid.EnableEditing(False)
        grid.EnableDragGridSize(False)
        grid.DisableDragRowSize()
        grid.DisableDragColSize()
        grid.SetCellHighlightPenWidth(0)
        grid.SetCellHighlightROPenWidth(0)
        grid.SetRowLabelAlignment(wx.ALIGN_LEFT, wx.ALIGN_CENTER)
        bold = grid.GetDefaultCellFont().Bold()
        stripe = wx.Colour("#f3f5f7")
        for c, name in enumerate(table.columns):
            grid.SetColLabelValue(c, name)
        for r, row in enumerate(table.rows):
            grid.SetRowLabelValue(r, row.label)
            for c, text in enumerate(row.cells):
                grid.SetCellValue(r, c, text)
                grid.SetCellAlignment(r, c, wx.ALIGN_RIGHT, wx.ALIGN_CENTER)
                if c in row.best:
                    grid.SetCellBackgroundColour(r, c, wx.Colour(SUMMARY_BEST_BG))
                    grid.SetCellTextColour(r, c, wx.Colour(SUMMARY_BEST_FG))
                    grid.SetCellFont(r, c, bold)
                else:
                    grid.SetCellBackgroundColour(r, c, stripe if r % 2 else wx.WHITE)
                    grid.SetCellTextColour(r, c, wx.Colour(presenter.TEXT_FG))
        grid.SetRowLabelSize(wx.grid.GRID_AUTOSIZE)
        grid.AutoSize()
        for c in range(len(table.columns)):
            grid.SetColSize(c, max(grid.GetColSize(c) + 16, 90))
        grid.SetMinSize(grid.GetBestSize())
        grid.Bind(wx.grid.EVT_GRID_SELECT_CELL, lambda e: e.Veto())  # display only
        outer.Add(grid, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.LEFT | wx.RIGHT, 12)

        btns = wx.BoxSizer(wx.HORIZONTAL)
        new_game = wx.Button(self, label="New Game")
        btns.Add(new_game, 0)
        btns.AddStretchSpacer()
        close = wx.Button(self, wx.ID_CLOSE, "Close")
        close.SetDefault()
        btns.Add(close, 0)
        outer.Add(btns, 0, wx.EXPAND | wx.ALL, 12)
        self.SetSizerAndFit(outer)
        self.SetEscapeId(wx.ID_CLOSE)

        new_game.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(NEW_GAME))
        close.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(wx.ID_CLOSE))
        self.CentreOnParent()
        close.SetFocus()

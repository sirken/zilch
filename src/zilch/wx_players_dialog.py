"""wxPython dialog for setting up a multiplayer game."""

from __future__ import annotations

import wx

from .players_common import MAX_PLAYERS, MIN_PLAYERS


class PlayersDialog(wx.Dialog):
    def __init__(self, parent: wx.Window, first_name: str = ""):
        super().__init__(parent, title="New Multiplayer Game", style=wx.DEFAULT_DIALOG_STYLE)
        outer = wx.BoxSizer(wx.VERTICAL)
        self._grid = wx.FlexGridSizer(cols=2, vgap=6, hgap=8)
        self._grid.AddGrowableCol(1)

        self._grid.Add(wx.StaticText(self, label="Players:"), 0, wx.ALIGN_CENTER_VERTICAL)
        self._count = wx.SpinCtrl(self, min=MIN_PLAYERS, max=MAX_PLAYERS, initial=2)
        self._grid.Add(self._count, 0)
        self._labels: list[wx.StaticText] = []
        self._edits: list[wx.TextCtrl] = []
        for i in range(MAX_PLAYERS):
            label = wx.StaticText(self, label=f"Player {i + 1}:")
            edit = wx.TextCtrl(self, value=first_name if i == 0 else "", size=(220, -1))
            edit.SetHint(f"Player {i + 1}")
            self._grid.Add(label, 0, wx.ALIGN_CENTER_VERTICAL)
            self._grid.Add(edit, 1, wx.EXPAND)
            self._labels.append(label)
            self._edits.append(edit)
        outer.Add(self._grid, 1, wx.EXPAND | wx.ALL, 12)
        self._min_entry = wx.CheckBox(self, label="Need 1,000 points in one turn to get on the board")
        self._min_entry.SetValue(True)
        outer.Add(self._min_entry, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)

        btns = wx.StdDialogButtonSizer()
        ok = wx.Button(self, wx.ID_OK, "Start")
        ok.SetDefault()
        btns.AddButton(ok)
        btns.AddButton(wx.Button(self, wx.ID_CANCEL, "Cancel"))
        btns.Realize()
        outer.Add(btns, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)
        self.SetSizer(outer)

        self._count.Bind(wx.EVT_SPINCTRL, lambda e: self._update_rows())
        self._update_rows()
        self.CentreOnParent()
        for edit in self._edits:
            if not edit.GetValue():
                edit.SetFocus()
                break

    def _update_rows(self) -> None:
        n = self._count.GetValue()
        for i, (label, edit) in enumerate(zip(self._labels, self._edits)):
            label.Show(i < n)
            edit.Show(i < n)
        self.Layout()
        self.Fit()

    def min_entry(self) -> bool:
        return self._min_entry.GetValue()

    def names(self) -> list[str]:
        n = self._count.GetValue()
        return [e.GetValue().strip() or f"Player {i + 1}" for i, e in enumerate(self._edits[:n])]

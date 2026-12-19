"""wxPython dialogs for setting up a multiplayer game and managing the player list."""

from __future__ import annotations

import wx

from . import db
from .players_common import MAX_PLAYERS, MIN_PLAYERS, duplicate_name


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
        self._edits: list[wx.ComboBox] = []
        for i in range(MAX_PLAYERS):
            label = wx.StaticText(self, label=f"Player {i + 1}:")
            edit = wx.ComboBox(self, size=(240, -1), style=wx.CB_DROPDOWN)
            edit.SetHint(f"Player {i + 1}")
            self._grid.Add(label, 0, wx.ALIGN_CENTER_VERTICAL)
            self._grid.Add(edit, 1, wx.EXPAND)
            self._labels.append(label)
            self._edits.append(edit)
        self._fill_names()
        if first_name:
            self._edits[0].SetValue(first_name)
        outer.Add(self._grid, 1, wx.EXPAND | wx.ALL, 12)

        manage = wx.Button(self, label="Manage Players…")
        outer.Add(manage, 0, wx.ALIGN_RIGHT | wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)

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
        manage.Bind(wx.EVT_BUTTON, self._on_manage)
        ok.Bind(wx.EVT_BUTTON, self._on_ok)
        self._update_rows()
        self.CentreOnParent()
        for edit in self._edits:
            if not edit.GetValue():
                edit.SetFocus()
                break

    def _fill_names(self) -> None:
        """(Re)load the drop-downs from the player pool, keeping typed names."""
        pool = db.player_names()
        for edit in self._edits:
            text = edit.GetValue()
            edit.Set(pool)
            edit.ChangeValue(text)

    def _on_manage(self, event: wx.CommandEvent) -> None:
        dlg = ManagePlayersDialog(self)
        dlg.ShowModal()
        dlg.Destroy()
        self._fill_names()

    def _on_ok(self, event: wx.CommandEvent) -> None:
        dup = duplicate_name(self.names())
        if dup:
            wx.MessageBox(f"“{dup}” is entered more than once.", "Duplicate Name",
                          wx.OK | wx.ICON_WARNING, self)
            return
        event.Skip()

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


class ManagePlayersDialog(wx.Dialog):
    """List of remembered player names with a Delete button."""

    def __init__(self, parent: wx.Window):
        super().__init__(parent, title="Manage Players",
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(wx.StaticText(self, label="Names offered when setting up a multiplayer game.\n"
                                            "Deleting a name keeps its games in the stats."),
                  0, wx.ALL, 12)
        self._list = wx.ListBox(self, size=(300, 240), style=wx.LB_EXTENDED)
        outer.Add(self._list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)
        row = wx.BoxSizer(wx.HORIZONTAL)
        self._delete = wx.Button(self, label="Delete")
        row.Add(self._delete, 0)
        row.AddStretchSpacer()
        close = wx.Button(self, wx.ID_CLOSE, "Close")
        close.SetDefault()
        row.Add(close, 0)
        outer.Add(row, 0, wx.EXPAND | wx.ALL, 12)
        self.SetSizerAndFit(outer)
        self.SetEscapeId(wx.ID_CLOSE)

        self._list.Bind(wx.EVT_LISTBOX, lambda e: self._update_buttons())
        self._delete.Bind(wx.EVT_BUTTON, self._on_delete)
        close.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(wx.ID_CLOSE))
        self._load()
        self.CentreOnParent()

    def _load(self) -> None:
        self._list.Set(db.player_names())
        self._update_buttons()

    def _update_buttons(self) -> None:
        self._delete.Enable(bool(self._list.GetSelections()))

    def _on_delete(self, event: wx.CommandEvent) -> None:
        names = [self._list.GetString(i) for i in self._list.GetSelections()]
        if not names:
            return
        what = f"“{names[0]}”" if len(names) == 1 else f"{len(names)} players"
        if wx.MessageBox(f"Remove {what} from the player list?", "Delete Players",
                         wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION, self) == wx.YES:
            for name in names:
                db.delete_player(name)
            self._load()

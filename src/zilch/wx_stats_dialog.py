"""wxPython stats dialog: per-player totals, top scores and a filterable game history."""

from __future__ import annotations

import wx

from . import db


class _SortableList(wx.ListCtrl):
    """Report-mode list that sorts on column-header click."""

    def __init__(self, parent: wx.Window, columns, height: int = -1, min_name: int = 140):
        super().__init__(parent, style=wx.LC_REPORT | wx.LC_SINGLE_SEL | wx.LC_HRULES,
                         size=(-1, height))
        self.columns = columns
        self.min_name = min_name
        self.rows: list[dict] = []
        self.sort_col: int | None = None
        self.sort_asc = True
        for i, (key, header, numeric) in enumerate(columns):
            fmt = wx.LIST_FORMAT_RIGHT if numeric else wx.LIST_FORMAT_LEFT
            self.InsertColumn(i, header, fmt)
        self.Bind(wx.EVT_LIST_COL_CLICK, self._on_col_click)
        # Subtle zebra stripe derived from the theme (works for light and dark).
        base = self.GetBackgroundColour()
        dark = (base.Red() + base.Green() + base.Blue()) / 3 < 128
        self._stripe = base.ChangeLightness(112 if dark else 96)

    def set_rows(self, rows: list[dict]) -> None:
        self.rows = list(rows)
        self._populate()

    def sort_by(self, col: int, ascending: bool) -> None:
        self.sort_col, self.sort_asc = col, ascending
        self._populate()

    def _on_col_click(self, event: wx.ListEvent) -> None:
        col = event.GetColumn()
        if col < 0:
            return
        asc = not self.sort_asc if col == self.sort_col else True
        self.sort_by(col, asc)

    def _populate(self) -> None:
        rows = self.rows
        if self.sort_col is not None:
            key = self.columns[self.sort_col][0]
            rows = sorted(rows, key=lambda r: r.get(key, ""), reverse=not self.sort_asc)
            self.ShowSortIndicator(self.sort_col, self.sort_asc)
        self.Freeze()
        self.DeleteAllItems()
        for r, row in enumerate(rows):
            for c, (key, _, numeric) in enumerate(self.columns):
                value = row.get(key, "")
                text = db.cell_text(key, value)
                if c == 0:
                    self.InsertItem(r, text)
                else:
                    self.SetItem(r, c, text)
            if r % 2:
                self.SetItemBackgroundColour(r, self._stripe)
        for c, (key, header, _) in enumerate(self.columns):
            self.SetColumnWidth(c, wx.LIST_AUTOSIZE if rows else wx.LIST_AUTOSIZE_USEHEADER)
            # Never narrower than the header text.
            hdr_w = self.GetTextExtent(header).width + 22
            if self.GetColumnWidth(c) < hdr_w:
                self.SetColumnWidth(c, hdr_w)
            if key == "name":
                self.SetColumnWidth(c, max(self.GetColumnWidth(c), self.min_name))
        self.Thaw()


class StatsDialog(wx.Dialog):
    def __init__(self, parent: wx.Window, default_type: db.GameType | None = None):
        super().__init__(parent, title="Stats", size=(1010, 860),
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        self._default_type = default_type
        self._types: list[db.GameType] = []
        outer = wx.BoxSizer(wx.VERTICAL)

        def heading(text: str) -> wx.StaticText:
            lbl = wx.StaticText(self, label=text)
            lbl.SetFont(lbl.GetFont().Bold())  # theme colour: readable in light and dark
            return lbl

        # Row 1: totals for every player.
        outer.Add(heading("Overall Stats"), 0, wx.LEFT | wx.RIGHT | wx.TOP, 12)
        self.players_list = _SortableList(self, db.PLAYER_COLUMNS, height=150, min_name=80)
        outer.Add(self.players_list, 0, wx.EXPAND | wx.ALL, 12)

        # Row 2: leaderboard for one kind of game, beside the best turns.
        boards = wx.BoxSizer(wx.HORIZONTAL)
        left = wx.BoxSizer(wx.VERTICAL)
        top_row = wx.BoxSizer(wx.HORIZONTAL)
        top_row.Add(heading("Top 5 for"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        self.type_choice = wx.Choice(self)
        top_row.Add(self.type_choice, 1, wx.ALIGN_CENTER_VERTICAL)
        left.Add(top_row, 0, wx.EXPAND)
        self.top_list = _SortableList(self, db.TOP_COLUMNS, height=150)
        left.Add(self.top_list, 1, wx.EXPAND | wx.TOP, 6)
        boards.Add(left, 1, wx.EXPAND | wx.RIGHT, 6)

        right = wx.BoxSizer(wx.VERTICAL)
        turns_row = wx.BoxSizer(wx.HORIZONTAL)
        # Same height as the leaderboard's heading row so the tables line up.
        turns_row.Add(heading("Top 5 Turns"), 0, wx.ALIGN_CENTER_VERTICAL)
        turns_row.Add(0, self.type_choice.GetBestSize().height)
        right.Add(turns_row, 0, wx.EXPAND)
        self.turns_list = _SortableList(self, db.TURN_COLUMNS, height=150)
        right.Add(self.turns_list, 1, wx.EXPAND | wx.TOP, 6)
        boards.Add(right, 1, wx.EXPAND | wx.LEFT, 6)
        outer.Add(boards, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)

        # Row 3: every result.

        hist_row = wx.BoxSizer(wx.HORIZONTAL)
        hist_row.Add(heading("Previous Games"), 0, wx.ALIGN_CENTER_VERTICAL)
        hist_row.AddStretchSpacer()
        self.count_label = wx.StaticText(self, label="")
        self.count_label.SetForegroundColour(wx.Colour("#78909c"))
        hist_row.Add(self.count_label, 0, wx.ALIGN_CENTER_VERTICAL)
        outer.Add(hist_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 12)

        self.filter_ctrl = wx.SearchCtrl(self)
        self.filter_ctrl.ShowCancelButton(True)
        self.filter_ctrl.SetDescriptiveText("Filter by any column…")
        outer.Add(self.filter_ctrl, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 12)

        self.hist_list = _SortableList(self, db.RESULT_COLUMNS)
        outer.Add(self.hist_list, 1, wx.EXPAND | wx.ALL, 12)

        btn_row = wx.BoxSizer(wx.HORIZONTAL)
        clear_btn = wx.Button(self, label="Clear Stats")
        btn_row.Add(clear_btn, 0)
        btn_row.AddStretchSpacer()
        close_btn = wx.Button(self, wx.ID_CLOSE, "Close")
        close_btn.SetDefault()
        btn_row.Add(close_btn, 0)
        outer.Add(btn_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)
        self.SetSizer(outer)
        self.SetMinSize(self.FromDIP(wx.Size(760, 700)))
        self.SetSize(self.FromDIP(wx.Size(1010, 860)))
        self.SetEscapeId(wx.ID_CLOSE)

        self.type_choice.Bind(wx.EVT_CHOICE, lambda e: self._load_leaderboard())
        self.filter_ctrl.Bind(wx.EVT_TEXT, lambda e: self._apply_filter())
        self.filter_ctrl.Bind(wx.EVT_SEARCHCTRL_CANCEL_BTN,
                              lambda e: self.filter_ctrl.SetValue(""))
        clear_btn.Bind(wx.EVT_BUTTON, self._on_clear)
        close_btn.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(wx.ID_CLOSE))

        self._load()
        self.CentreOnParent()
        self.filter_ctrl.SetFocus()

    def _load(self) -> None:
        types = db.game_types()
        if self._default_type and self._default_type not in types:
            types.append(self._default_type)
        self._types = types
        self.type_choice.Set([db.leaderboard_label(t) for t in types])
        if types:
            idx = types.index(self._default_type) if self._default_type in types else 0
            self.type_choice.SetSelection(idx)
        self._load_leaderboard()

        self.players_list.set_rows(db.player_stats())
        if self.players_list.sort_col is None:
            self.players_list.sort_by(1, False)  # most games first

        self.turns_list.set_rows(db.top_turns(5))
        self.turns_list.sort_by(0, True)

        self._rows = db.all_results()
        if self.hist_list.sort_col is None:
            self.hist_list.sort_col, self.hist_list.sort_asc = 0, False  # newest first
        self._apply_filter()

    def _load_leaderboard(self) -> None:
        idx = self.type_choice.GetSelection()
        rows = db.leaderboard(self._types[idx]) if 0 <= idx < len(self._types) else []
        self.top_list.set_rows(rows)
        self.top_list.sort_by(0, True)

    def _apply_filter(self) -> None:
        needle = self.filter_ctrl.GetValue().strip()
        rows = [r for r in self._rows if db.row_matches(r, db.RESULT_COLUMNS, needle)
                or db.row_matches(_formatted(r), db.RESULT_COLUMNS, needle)]
        self.hist_list.set_rows(rows)
        total = len(self._rows)
        self.count_label.SetLabel(f"{len(rows)} of {total}" if needle else f"{total} results")
        self.Layout()

    def _on_clear(self, event: wx.CommandEvent) -> None:
        if wx.MessageBox("Delete all saved games and scores?", "Clear Stats",
                         wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION, self) == wx.YES:
            db.clear_stats()
            self._load()


def _formatted(row: dict) -> dict:
    """Row with numbers formatted as displayed (so "1,250" matches too)."""
    return {k: f"{v:,}" if isinstance(v, int) else v for k, v in row.items()}

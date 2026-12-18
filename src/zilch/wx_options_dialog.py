"""wxPython options dialog."""

from __future__ import annotations

import wx

from . import config


class OptionsDialog(wx.Dialog):
    """Modal dialog. ``.result`` holds the saved settings, or None on cancel."""

    def __init__(self, parent: wx.Window, settings: dict):
        super().__init__(parent, title="Options", style=wx.DEFAULT_DIALOG_STYLE)
        self._settings = dict(settings)
        self.result: dict | None = None
        outer = wx.BoxSizer(wx.VERTICAL)

        rules_box = wx.StaticBoxSizer(wx.VERTICAL, self, "Rules")
        rb = rules_box.GetStaticBox()
        self._min_entry = wx.CheckBox(rb, label="Need 1,000 points in one turn to get on the board")
        self._min_entry.SetValue(bool(self._settings.get("min_entry_enabled", True)))
        rules_box.Add(self._min_entry, 0, wx.ALL, 6)
        row = wx.BoxSizer(wx.HORIZONTAL)
        row.Add(wx.StaticText(rb, label="Number of rounds:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        self._rounds = wx.SpinCtrl(rb, min=config.MIN_ROUNDS, max=config.MAX_ROUNDS,
                                   initial=config.rounds(self._settings))
        row.Add(self._rounds, 0)
        rules_box.Add(row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        note = wx.StaticText(rb, label="Rule changes take effect in the next game.")
        note.SetForegroundColour(wx.Colour("#78909c"))
        rules_box.Add(note, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        outer.Add(rules_box, 0, wx.EXPAND | wx.ALL, 10)

        player_box = wx.StaticBoxSizer(wx.HORIZONTAL, self, "Player")
        pb = player_box.GetStaticBox()
        player_box.Add(wx.StaticText(pb, label="Name:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 6)
        self._name = wx.TextCtrl(pb, value=self._settings.get("player_name", ""))
        self._name.SetHint("Asked for at the end of your first game")
        player_box.Add(self._name, 1, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 6)
        outer.Add(player_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        btns = wx.StdDialogButtonSizer()
        save = wx.Button(self, wx.ID_OK, "Save")
        save.SetDefault()
        btns.AddButton(save)
        btns.AddButton(wx.Button(self, wx.ID_CANCEL, "Cancel"))
        btns.Realize()
        outer.Add(btns, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        self.SetSizerAndFit(outer)
        self.SetMinSize((400, -1))
        self.Fit()
        self.CentreOnParent()
        save.Bind(wx.EVT_BUTTON, self._on_save)

    def _on_save(self, event: wx.CommandEvent) -> None:
        self._settings["min_entry_enabled"] = self._min_entry.GetValue()
        self._settings["rounds"] = self._rounds.GetValue()
        self._settings["player_name"] = self._name.GetValue().strip()
        self.result = self._settings
        self.EndModal(wx.ID_OK)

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

        gameplay_box = wx.StaticBoxSizer(wx.VERTICAL, self, "Gameplay")
        self._auto_roll = wx.CheckBox(gameplay_box.GetStaticBox(),
                                      label="Auto-roll the next turn after banking")
        self._auto_roll.SetValue(bool(self._settings.get("auto_roll_after_bank", True)))
        gameplay_box.Add(self._auto_roll, 0, wx.ALL, 6)
        self._auto_roll_new = wx.CheckBox(gameplay_box.GetStaticBox(),
                                          label="Auto-roll when starting a new game")
        self._auto_roll_new.SetValue(bool(self._settings.get("auto_roll_new_game", True)))
        gameplay_box.Add(self._auto_roll_new, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        self._auto_all_valid = wx.CheckBox(gameplay_box.GetStaticBox(),
                                           label="Auto-select all dice when all are valid")
        self._auto_all_valid.SetValue(bool(self._settings.get("auto_select_all_valid", True)))
        gameplay_box.Add(self._auto_all_valid, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        self._auto_select = wx.CheckBox(gameplay_box.GetStaticBox(),
                                        label="Auto-select dice when only one option exists")
        self._auto_select.SetValue(bool(self._settings.get("auto_select_single", True)))
        gameplay_box.Add(self._auto_select, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        self._auto_triples = wx.CheckBox(gameplay_box.GetStaticBox(),
                                         label="Auto-select triples and above")
        self._auto_triples.SetValue(bool(self._settings.get("auto_select_triples", True)))
        gameplay_box.Add(self._auto_triples, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        # 1s and 5s: one choice of three.
        self._ones_fives: dict[str, wx.RadioButton] = {}
        current = config.ones_fives_mode(self._settings)
        for n, (mode, label) in enumerate([
            ("all", "Auto-select all 5s and 1s"),
            ("single", "Auto-select a single 1 or single 5"),
            ("none", "Do not auto-select 1s and 5s"),
        ]):
            rb = wx.RadioButton(gameplay_box.GetStaticBox(), label=label,
                                style=wx.RB_GROUP if n == 0 else 0)
            rb.SetValue(mode == current)
            self._ones_fives[mode] = rb
            gameplay_box.Add(rb, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        outer.Add(gameplay_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 10)

        rules_box = wx.StaticBoxSizer(wx.VERTICAL, self, "Rules")
        rb = rules_box.GetStaticBox()
        self._min_entry = wx.CheckBox(rb, label="1,000 points required in one turn to get on the board")
        self._min_entry.SetValue(config.single_min_entry(self._settings))
        rules_box.Add(self._min_entry, 0, wx.ALL, 6)
        end = wx.FlexGridSizer(cols=2, vgap=6, hgap=8)
        self._by_rounds = wx.RadioButton(rb, label="End after a number of rounds:", style=wx.RB_GROUP)
        self._by_points = wx.RadioButton(rb, label="End after number of points:")
        self._rounds = wx.SpinCtrl(rb, min=config.MIN_ROUNDS, max=config.MAX_ROUNDS,
                                   initial=config.rounds(self._settings))
        self._target = wx.SpinCtrl(rb, min=config.MIN_TARGET, max=config.MAX_TARGET,
                                   initial=config.target_points(self._settings))
        self._target.SetIncrement(config.TARGET_STEP)
        end.Add(self._by_rounds, 0, wx.ALIGN_CENTER_VERTICAL)
        end.Add(self._rounds, 0)
        end.Add(self._by_points, 0, wx.ALIGN_CENTER_VERTICAL)
        end.Add(self._target, 0)
        rules_box.Add(end, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        if config.end_mode(self._settings) == "points":
            self._by_points.SetValue(True)
        else:
            self._by_rounds.SetValue(True)
        for rbtn in (self._by_rounds, self._by_points):
            rbtn.Bind(wx.EVT_RADIOBUTTON, lambda e: self._sync_end_mode())
        self._sync_end_mode()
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

    def _sync_end_mode(self) -> None:
        self._rounds.Enable(self._by_rounds.GetValue())
        self._target.Enable(self._by_points.GetValue())

    def _on_save(self, event: wx.CommandEvent) -> None:
        self._settings["auto_roll_after_bank"] = self._auto_roll.GetValue()
        self._settings["auto_roll_new_game"] = self._auto_roll_new.GetValue()
        self._settings["auto_select_single"] = self._auto_select.GetValue()
        self._settings["auto_select_all_valid"] = self._auto_all_valid.GetValue()
        self._settings["auto_select_triples"] = self._auto_triples.GetValue()
        self._settings["auto_select_ones_fives"] = next(
            mode for mode, rb in self._ones_fives.items() if rb.GetValue()
        )
        self._settings["single_min_entry"] = self._min_entry.GetValue()
        self._settings["end_mode"] = "points" if self._by_points.GetValue() else "rounds"
        self._settings["rounds"] = self._rounds.GetValue()
        self._settings["target_points"] = self._target.GetValue()
        self._settings["player_name"] = self._name.GetValue().strip()
        self.result = self._settings
        self.EndModal(wx.ID_OK)

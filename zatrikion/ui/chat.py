"""Chat with the opponent in a Lichess game. It can be hidden or muted."""

from gi.repository import GLib, Gtk, Pango

from ..i18n import _
from . import ds
from .widgets import button, label


class Chat(Gtk.Box):
    def __init__(self, window, send, report):
        """send(text, failed) posts a message. report() opens the game on Lichess."""
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=ds.S2)
        self.window = window
        self._send = send
        self.opponent = ""
        self._lines = []  # (username, text)
        self._muted = False

        self._show = button(_("Show Chat"), lambda: self._set_shown(True), "flat")
        self.append(self._show)

        header = ds.box(horizontal=True, gap=ds.S2)
        header.append(label(_("Chat"), "heading", hexpand=True))
        self._mute = Gtk.ToggleButton(label=_("Mute"), css_classes=["flat"],
                                      tooltip_text=_("Hide your opponent's messages"))
        self._mute.connect("toggled", self._muted_changed)
        header.append(self._mute)
        header.append(button(_("Hide"), lambda: self._set_shown(False), "flat"))

        self._list = ds.box(gap=ds.S1, valign=Gtk.Align.START)
        self._scroller = Gtk.ScrolledWindow(child=self._list, min_content_height=120,
                                            max_content_height=160,
                                            hscrollbar_policy=Gtk.PolicyType.NEVER)
        self._entry = Gtk.Entry(placeholder_text=_("Message"), max_length=140)
        self._entry.connect("activate", self._submit)
        self._error = label("", "dimmed", "caption", visible=False)
        report_button = button(_("Report or Block on Lichess"), report, "flat")
        self._body = ds.box(header, self._scroller, self._entry, self._error,
                            report_button, gap=ds.S2, css_classes=["card", "padded"])
        self.append(self._body)
        self.apply()

    def apply(self):
        """Follow the setting, which Preferences can change too."""
        shown = self.window.settings["show_chat"]
        self._body.set_visible(shown)
        self._show.set_visible(not shown)

    def _set_shown(self, shown):
        self.window.settings["show_chat"] = shown
        self.apply()

    def load(self, messages):
        """Earlier messages, placed before any that arrived meanwhile."""
        old = [(m.get("user", ""), m.get("text", "")) for m in messages]
        live = [line for line in self._lines if line not in old]
        self._lines = old + live
        self._redraw()

    def add(self, username, text):
        self._lines.append((username, text))
        self._redraw()

    def _muted_changed(self, toggle):
        self._muted = toggle.get_active()
        self._redraw()

    def _redraw(self):
        while child := self._list.get_first_child():
            self._list.remove(child)
        for username, text in self._lines:
            if self._muted and username.lower() == self.opponent.lower():
                continue
            # Plain text only: other people write these.
            line = label(f"{username}: {text}", selectable=True)
            line.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
            self._list.append(line)

        def to_end():
            adjustment = self._scroller.get_vadjustment()
            adjustment.set_value(adjustment.get_upper())
            return False

        GLib.idle_add(to_end)

    def _submit(self, entry):
        text = entry.get_text().strip()
        if not text:
            return
        entry.set_text("")
        self._error.set_visible(False)

        def failed(message):
            entry.set_text(text)
            self._error.set_label(message)
            self._error.set_visible(True)

        self._send(text, failed)

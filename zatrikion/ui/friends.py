"""Who you follow on Lichess and is online now."""

import time
import urllib.parse

from gi.repository import Adw, Gtk

from ..i18n import _
from .util import run_async
from .widgets import button


class Friends(Adw.PreferencesGroup):
    def __init__(self, window, challenge):
        super().__init__(title=_("Friends online"))
        self.window = window
        self._challenge = challenge
        self._rows = []
        self._loaded = 0.0
        self._request = 0
        self.set_header_suffix(button(_("Refresh"), lambda: self.refresh(True), "flat"))
        self._add = Adw.EntryRow(title=_("Add a friend by username"),
                                 show_apply_button=True)
        self._add.connect("apply", self._follow)
        self.add(self._add)
        self.connect("map", lambda _w: self.refresh())

    def clear(self):
        self._request += 1
        self._loaded = 0.0
        self._show([])

    def refresh(self, force=False):
        client = self.window.lichess
        if not client.token or (not force and time.monotonic() - self._loaded < 30):
            return
        self._loaded = time.monotonic()
        self._request += 1
        request = self._request

        def fetch():
            ids = [user["id"] for user in client.following()]
            return [u for u in client.statuses(ids) if u.get("online")] if ids else []

        def done(users):
            if request == self._request:
                self._show([self._friend(u) for u in users]
                           or [Adw.ActionRow(title=_("No friends online"))])

        def failed(error):
            if request != self._request:
                return
            if getattr(error, "status", None) in (401, 403):
                # Signed in before this feature asked for the friends list.
                row = Adw.ButtonRow(title=_("Sign in again to see your friends"))
                row.connect("activated", lambda _row: self.window.sign_in())
            else:
                row = Adw.ActionRow(title=str(error), use_markup=False)
            self._show([row])

        run_async(fetch, done, failed)

    def _show(self, rows):
        self.remove(self._add)
        for row in self._rows:
            self.remove(row)
        self._rows = rows
        for row in rows:
            self.add(row)
        self.add(self._add)

    def _friend(self, user):
        name = user["name"]
        row = Adw.ActionRow(title=name, use_markup=False,
                            subtitle=_("Playing") if user.get("playing") else _("Online"))
        if user.get("playing"):
            url = f"{self.window.lichess.host}/@/{urllib.parse.quote(name)}/tv"
            action = button(_("Watch on Lichess"), lambda: Gtk.UriLauncher(
                uri=url).launch(self.window, None, None), valign=Gtk.Align.CENTER)
        else:
            action = button(_("Challenge"), lambda: self._challenge(name),
                            valign=Gtk.Align.CENTER)
        row.add_suffix(action)
        return row

    def _follow(self, row):
        name = row.get_text().strip()
        if not name:
            return
        client = self.window.lichess

        def done(_result):
            row.set_text("")
            self.window.toast(_("You now follow {name}.").format(name=name))
            self.refresh(True)

        run_async(lambda: client.follow(name), done,
                  lambda error: self.window.toast(str(error)))

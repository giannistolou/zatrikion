"""First run, and later changes: whose games to import."""

from gi.repository import Adw, Gtk

from .. import APP_ID
from ..core.importer import account_exists
from ..i18n import _
from . import ds
from .util import run_async
from .widgets import button, label

FIELDS = (("lichess_user", "lichess", _("Lichess username")),
          ("chesscom_user", "chess.com", _("Chess.com username")))


class WelcomePage:
    def __init__(self, window):
        self.window = window
        first = not window.settings["welcomed"]
        box = ds.pad(ds.box(gap=ds.S4, valign=Gtk.Align.CENTER), ds.S5)
        box.append(Gtk.Image(icon_name=APP_ID, pixel_size=112))
        box.append(label(_("Whose games should we study?") if first
                         else _("Your chess accounts"), "title-1",
                         justify=Gtk.Justification.CENTER, xalign=0.5))
        box.append(label(_("Add one username or both. Your finished games are public, "
                           "so no password is needed."), "dimmed",
                         justify=Gtk.Justification.CENTER, xalign=0.5))
        group = Adw.PreferencesGroup()
        self.rows = {}
        for key, _source, title in FIELDS:
            row = Adw.EntryRow(title=title, text=window.settings[key])
            row.connect("changed", self._changed)
            row.connect("entry-activated", lambda _row: self.submit())
            group.add(row)
            self.rows[key] = row
        box.append(group)
        self._error = label("", "card", "padded", "bad", visible=False)
        box.append(self._error)
        self._submit = button(_("Import My Games"), self.submit, "pill",
                              "suggested-action")
        box.append(self._submit)
        if first:
            box.append(button(_("Skip for Now"), self._skip, "flat", "pill"))

        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar(show_title=False))
        view.set_content(Gtk.ScrolledWindow(
            hscrollbar_policy=Gtk.PolicyType.NEVER,
            child=Adw.Clamp(maximum_size=440, child=box)))
        self.page = Adw.NavigationPage(title=_("Accounts"), child=view)
        self._closed = False

    def close(self):
        self._closed = True

    def _changed(self, row):
        row.remove_css_class("error")
        self._error.set_visible(False)

    def _skip(self):
        self.window.settings["welcomed"] = True
        self.window.close_page()

    def _fail(self, text, rows=()):
        self._submit.set_sensitive(True)
        self._submit.set_label(_("Import My Games"))
        self._error.set_label(text)
        self._error.set_visible(True)
        for row in rows:
            row.add_css_class("error")

    def submit(self):
        names = {key: row.get_text().strip() for key, row in self.rows.items()}
        if not any(names.values()):
            self._fail(_("Type at least one username."), self.rows.values())
            return
        self._submit.set_sensitive(False)
        self._submit.set_label(_("Checking"))

        def check():
            return [key for key, source, _title in FIELDS
                    if names[key] and not account_exists(source, names[key])]

        def done(missing):
            if self._closed:
                return
            if missing:
                self._fail(_("No account has that name. Check the spelling."),
                           [self.rows[key] for key in missing])
                return
            for key, value in names.items():
                self.window.settings[key] = value
            self.window.settings["welcomed"] = True
            self.window.close_page()
            self.window.show_tab("games")
            self.window.library.refresh_accounts()
            self.window.library.import_games()

        run_async(check, done, lambda error: self._closed or self._fail(str(error)))

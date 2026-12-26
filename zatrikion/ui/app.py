import os

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Adw, Gio, GLib, Gtk

from .. import APP_ID, APP_NAME, EMAIL, VERSION
from ..core.settings import Settings
from ..core.store import Store
from ..i18n import _
from . import style
from .window import Window

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.DEFAULT_FLAGS)

    def do_startup(self):
        Adw.Application.do_startup(self)
        style.install()
        Gtk.Window.set_default_icon_name(APP_ID)
        display_icons = os.path.join(ROOT, "data", "icons")
        if os.path.isdir(display_icons):
            from gi.repository import Gdk
            Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).add_search_path(
                display_icons)
        for name, handler, keys in (("quit", self._quit, ["<Control>q"]),
                                    ("about", self._about, [])):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", handler)
            self.add_action(action)
            self.set_accels_for_action(f"app.{name}", keys)
        self.set_accels_for_action("win.preferences", ["<Control>comma"])
        self.set_accels_for_action("win.shortcuts", ["<Control>question"])

    def do_activate(self):
        window = self.props.active_window
        if not window:
            data = os.path.join(GLib.get_user_data_dir(), "zatrikion")
            config = os.path.join(GLib.get_user_config_dir(), "zatrikion")
            # Carry over what was saved under the old name.
            for new in (data, config):
                old = os.path.join(os.path.dirname(new), "brownbear-chess")
                if os.path.isdir(old) and not os.path.exists(new):
                    os.rename(old, new)
            os.makedirs(data, mode=0o700, exist_ok=True)
            os.makedirs(config, mode=0o700, exist_ok=True)
            window = Window(self, Settings(os.path.join(config, "settings.json")),
                            Store(os.path.join(data, "games.db")))
            style.set_theme(window.settings["theme"])
        window.present()

    def _quit(self, *_):
        window = self.props.active_window
        if window:
            window.close()

    def _about(self, *_):
        Adw.AboutDialog(
            application_name=APP_NAME, application_icon=APP_ID, version=VERSION,
            developer_name="Giannis Apostolou",
            website="https://giannistolou.gr", support_url=f"mailto:{EMAIL}",
            license_type=Gtk.License.GPL_3_0,
            comments=_("A side project. "
                       "Play on Lichess, solve Lichess puzzles and review your "
                       "games with Stockfish. Not affiliated with Lichess or "
                       "Chess.com."),
        ).present(self.props.active_window)


def main(argv):
    GLib.set_application_name(APP_NAME)
    return App().run(argv)

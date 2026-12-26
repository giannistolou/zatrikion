"""The Games tab: import from Lichess and Chess.com, analyze, open."""

import datetime
import threading

from gi.repository import Adw, Gio, GLib, GObject, Gtk, Pango

from ..core import importer
from ..i18n import _, ngettext
from . import ds
from .names import site_name, speed_name
from .util import on_main, run_async
from .widgets import label, button


class GameItem(GObject.Object):
    def __init__(self, row):
        super().__init__()
        self.row = dict(row)


CHECK_EVERY = 2 * 60 * 1_000_000  # microseconds between checks on coming back
AUTO_EVERY = 15 * 60  # seconds between checks while the app stays open


class LibraryPage(Gtk.Box):
    def __init__(self, window):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.window = window
        self._bound = {}  # game id -> the row widget showing it
        self._importing = None
        self._quiet = False  # an import nobody asked for: no progress, no errors
        self._last_check = None
        self._last_reload = 0
        self.connect("map", lambda _w: self.check_new())

        self._search = Gtk.SearchEntry(placeholder_text=_("Search players or openings"),
                                       hexpand=True)
        self._search.connect("search-changed", lambda _entry: self.reload())
        self._import = button(_("Import Games"), self.import_games, "pill")
        self._analyze = button(_("Analyze All"), self.analyze_all, "pill",
                               "suggested-action")
        # Wraps onto a second line when the window is narrow or the words are long.
        bar = Adw.WrapBox(child_spacing=ds.S2, line_spacing=ds.S2,
                          justify=Adw.JustifyMode.FILL)
        for widget in (self._search, self._import, self._analyze):
            bar.append(widget)

        self._accounts = Gtk.ListBox(css_classes=["boxed-list"],
                                     selection_mode=Gtk.SelectionMode.NONE)
        self._progress = Gtk.ProgressBar(show_text=True, visible=False)
        self._checked = label("", "dimmed", "caption", xalign=0.5, visible=False)
        head = ds.box(bar, self._accounts, self._checked, self._progress, gap=ds.S3)
        ds.pad(head, ds.S5)
        head.set_margin_bottom(ds.S3)
        self.append(Adw.Clamp(maximum_size=ds.COLUMN, child=head))

        self._model = Gio.ListStore(item_type=GameItem)
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._setup_row)
        factory.connect("bind", self._bind_row)
        factory.connect("unbind", self._unbind_row)
        self._list = Gtk.ListView(model=Gtk.NoSelection(model=self._model),
                                  factory=factory, single_click_activate=True,
                                  show_separators=True)
        self._list.connect("activate", lambda _list, position: window.open_review(
            self._model.get_item(position).row["id"]))
        self._list.add_css_class("card")
        self._list.set_margin_start(ds.S5)
        self._list.set_margin_end(ds.S5)
        clamp = Adw.ClampScrollable(child=self._list,
                                    maximum_size=ds.COLUMN)
        self._stack = Gtk.Stack(vexpand=True)
        scroller = Gtk.ScrolledWindow(child=clamp, margin_bottom=ds.S5,
                                      propagate_natural_height=True,
                                      valign=Gtk.Align.START)
        self._stack.add_named(scroller, "list")
        self._stack.add_named(ds.empty_state(
            _("No games yet"), _("Import your games from Lichess and Chess.com."),
            button(_("Import Games"), self.import_games, "pill", "suggested-action")),
            "empty")
        self.append(self._stack)
        self.refresh_accounts()
        self.reload()
        self._timer = GLib.timeout_add_seconds(
            AUTO_EVERY, self._tick)

    def _tick(self):
        self.window.refresh_charts()  # "7 days" moves on without new games too
        self.check_new(True)
        return True

    def close(self):
        GLib.source_remove(self._timer)

    def refresh_accounts(self):
        """Show whose games are here, and how many."""
        self._accounts.remove_all()
        settings, store = self.window.settings, self.window.store
        for key, source, site in (("lichess_user", "lichess", "Lichess"),
                                  ("chesscom_user", "chess.com", "Chess.com")):
            name = settings[key]
            row = Adw.ActionRow(use_markup=False,
                                title=f"{site}: {name}" if name else site)
            row.set_subtitle(ngettext("{n} game imported", "{n} games imported",
                                      store.count(source, name)).format(
                                 n=store.count(source, name))
                             if name else _("Not added yet"))
            row.add_suffix(button(_("Change") if name else _("Add"),
                                  self.window.show_accounts, "flat",
                                  valign=Gtk.Align.CENTER))
            self._accounts.append(row)

    def _setup_row(self, _factory, item):
        square = Gtk.Label(css_classes=["square"], valign=Gtk.Align.CENTER)
        title = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END,
                          css_classes=["heading"])
        meta = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END,
                         css_classes=["dimmed", "caption"])
        text = ds.box(title, meta, gap=ds.S1, hexpand=True, valign=Gtk.Align.CENTER)
        score = Gtk.Label(xalign=1, css_classes=["title-4"])
        status = Gtk.Label(xalign=1, css_classes=["dimmed", "caption"])
        state = ds.box(score, status, gap=ds.S1, valign=Gtk.Align.CENTER)
        row = ds.pad(ds.box(square, text, state, horizontal=True, gap=ds.S3), ds.S2)
        row.square, row.title, row.meta = square, title, meta
        row.score, row.status = score, status
        item.set_child(row)

    def _bind_row(self, _factory, item):
        game, row = item.get_item().row, item.get_child()
        self._bound[game["id"]] = (row, item.get_item())
        row.title.set_label(f"{game['white']} – {game['black']}")
        date = datetime.date.fromtimestamp(game["played"] / 1000).strftime("%x")
        row.meta.set_label("  ".join(filter(None, (
            date, site_name(game["source"]), speed_name(game["speed"]), game["opening"]))))
        mine = "black" if game["black"].lower() == game["username"] else "white"
        result = game["result"]
        kind = ("draw" if result == "1/2-1/2"
                else "win" if (result == "1-0") == (mine == "white") else "loss")
        letter, name = {"win": (_("W"), _("Won")), "loss": (_("L"), _("Lost")),
                        "draw": (_("D"), _("Drawn"))}[kind]
        row.square.set_label(letter)
        row.square.set_tooltip_text(name)
        row.square.set_css_classes(["square", kind])
        self._show_status(row, game)

    def _unbind_row(self, _factory, item):
        self._bound.pop(item.get_item().row["id"], None)

    def _show_status(self, row, game):
        """Accuracy once analyzed, otherwise where the game is in the queue."""
        mine = "black" if game["black"].lower() == game["username"] else "white"
        accuracy = game[f"accuracy_{mine}"] if game["analysed"] else None
        analyzer = self.window.analyzer
        state = (analyzer.state(game["id"])
                 if analyzer and analyzer.active and not analyzer.stopped else None)
        row.score.set_label("" if accuracy is None else f"{accuracy}%")
        row.score.set_visible(accuracy is not None)
        if isinstance(state, int):
            status = _("Analyzing {percent}%").format(percent=state)
        elif state == "queued":
            status = _("Queued")
        else:
            status = _("Analyzed") if game["analysed"] else _("Not analyzed")
        row.status.set_label(status)

    def update_row(self, game_id):
        """Refresh one game in place, so the list does not jump."""
        shown = self._bound.get(game_id)
        if not shown:
            return
        row, item = shown
        brief = self.window.store.brief(game_id)
        if brief:
            item.row.update(dict(brief))
        self._show_status(row, item.row)

    def refresh_rows(self):
        for game_id in list(self._bound):
            self.update_row(game_id)

    def show_progress(self):
        """One line on how much is analyzed, and the button to match."""
        if self._importing:
            return
        analyzer = self.window.analyzer
        running = bool(analyzer and analyzer.active and not analyzer.stopped)
        done, total = self.window.store.counts()
        self._progress.set_visible(running or done < total)
        self._progress.set_fraction(done / total if total else 0)
        text = _("{done} of {total} games analyzed").format(done=done, total=total)
        if running:
            text += ". " + (_("Paused during your live game.") if analyzer.paused
                            else _("Analyzing older games slowly.") if analyzer.older
                            else _("Working in the background."))
        self._progress.set_text(text)
        self._analyze.set_label(
            _("Stop Analysis") if running and not analyzer.older and not self._unqueued()
            else _("Analyze All"))

    def _unqueued(self):
        """Games still needing analysis that are not in the running queue."""
        known = self.window.analyzer.known()
        return [i for i in self.window.store.pending() if i not in known]

    def reload(self):
        self.refresh_accounts()
        self.window.play.show_ratings()
        games = self.window.store.list(self._search.get_text().strip())
        self._model.splice(0, self._model.get_n_items(), [GameItem(g) for g in games])
        empty = not games and not self._search.get_text()
        self._stack.set_visible_child_name("empty" if empty else "list")
        self.show_progress()

    def _reload_occasionally(self):
        if GLib.get_monotonic_time() - self._last_reload > 3_000_000:
            self._last_reload = GLib.get_monotonic_time()
            self.reload()

    # Import

    def check_new(self, force=False):
        """Fetch games finished since last time, without being asked."""
        settings = self.window.settings
        accounts = settings["lichess_user"].strip() or settings["chesscom_user"].strip()
        now = GLib.get_monotonic_time()
        recent = (self._last_check is not None
                  and now - self._last_check < CHECK_EVERY)
        if accounts and self.window.online and not self._importing and (force or not recent):
            self.import_games(quiet=True)

    def _show_importing(self):
        self._quiet = False
        self._import.set_label(_("Stop Import"))
        self._progress.set_visible(True)
        self._progress.set_text(_("Importing"))

    def import_games(self, quiet=False):
        if self._importing:
            if self._quiet:  # asked for while already checking: show it
                self._show_importing()
            else:
                self._importing.set()
            return
        settings = self.window.settings
        lichess_user = settings["lichess_user"].strip()
        chesscom_user = settings["chesscom_user"].strip()
        if not lichess_user and not chesscom_user:
            self.window.show_accounts()
            return
        stop = self._importing = threading.Event()
        self._last_check = GLib.get_monotonic_time()
        self._quiet = quiet
        if not quiet:
            self._show_importing()
        store, client = self.window.store, self.window.lichess

        def progress(source):
            def report(count):
                if self._quiet:
                    return
                on_main(self._progress.pulse)
                on_main(self._progress.set_text, _("Importing from {source}: {count} new")
                        .format(source=source, count=count))
                on_main(self._reload_occasionally)
            return report

        def work():
            before, errors, live = store.counts()[1], [], None
            for name, run in (
                    ("Lichess", lichess_user and (lambda report: importer.import_lichess(
                        store, client, lichess_user, report, stop))),
                    ("Chess.com", chesscom_user and (lambda report: importer.import_chesscom(
                        store, chesscom_user, report, stop)))):
                if not run or stop.is_set():
                    continue
                try:
                    run(progress(name))
                except Exception as error:
                    errors.append(f"{name}: {error}")
            if lichess_user and not stop.is_set():
                try:
                    live = {lichess_user.lower(): importer.lichess_ratings(lichess_user)}
                except Exception as error:  # the last saved ratings stay
                    errors.append(f"Lichess: {error}")
            return store.counts()[1] - before, errors, live

        def done(result):
            added, errors, live = result
            if live:
                settings["lichess_ratings"] = live
            if not errors:
                self._checked.set_label(_(
                    "Last checked {time}. New games are checked every 15 minutes."
                ).format(time=datetime.datetime.now().strftime("%H:%M")))
                self._checked.set_visible(True)
            quiet, self._quiet = self._quiet, False
            self._importing = None
            self._import.set_label(_("Import Games"))
            if added or not quiet:  # rebuilding the list scrolls it to the top
                self.reload()
                self.window.auto_analyze()
            self.window.refresh_charts()
            if quiet and not added:
                return
            self.window.toast(errors[0] if errors and not quiet else ngettext(
                "{n} new game.", "{n} new games.", added).format(n=added))

        run_async(work, done)

    # Analysis

    def analyze_all(self):
        analyzer = self.window.analyzing()
        if analyzer and not analyzer.older and not self._unqueued():
            self.window.stop_analysis()
            self.refresh_rows()
            return
        if not self.window.engine_allowed():
            return
        pending = self.window.store.pending()
        if not pending:
            self.window.toast(_("Every game is already analyzed."))
            return
        self.window.stop_older()  # restart at full speed
        self.window.analyze(pending, self.window.settings["workers"])

"""Main window: three tabs, plus game and review pages on top."""

import threading

from gi.repository import Adw, Gio, GLib, Gtk

from .. import APP_ID, APP_NAME
from ..core import coach, importer, oauth, pgn
from ..core.analysis import BatchAnalyzer, find_engine
from ..core.lichess import Lichess
from ..i18n import _
from . import ds, secret, sounds, style
from .game import LiveGame, LocalGame
from .library import LibraryPage
from .local2 import ClockPage, TwoPlayerGame
from .mistakes import PracticePage
from .play import PlayPage
from .puzzles import PuzzlesPage
from .review import ReviewPage
from .stats import StatsPage
from .util import on_main, run_async
from .welcome import WelcomePage


class Window(Adw.ApplicationWindow):
    def __init__(self, app, settings, store):
        super().__init__(application=app, title=APP_NAME, default_width=1000,
                         default_height=720, width_request=360, height_request=480)
        self.settings = settings
        sounds.enabled = settings["sounds"]
        self.store = store
        self.lichess = Lichess()
        self.account_id = None
        self.live_games = set()  # real-time games in progress: no engine meanwhile
        self._network = Gio.NetworkMonitor.get_default()
        self.online = self._network.get_network_available()
        self._pages = {}
        self._events = None
        self._events_stop = threading.Event()
        self._signing_in = None
        self.analyzer = None
        self._auto_stopped = False
        self._unreadable = set()  # games analysis gave up on

        self._toasts = Adw.ToastOverlay()
        self._navigation = Adw.NavigationView()
        self._navigation.connect("popped", self._popped)
        self._toasts.set_child(self._navigation)
        self.set_content(self._toasts)

        self.play = PlayPage(self)
        self.puzzles = PuzzlesPage(self)
        self.library = LibraryPage(self)
        self.stats = StatsPage(self)
        stack = self._stack = Adw.ViewStack()
        for child, name, title in (
                (self.play, "play", _("Play")),
                (self.puzzles, "puzzles", _("Puzzles")),
                (self.library, "games", _("Games")),
                (self.stats, "stats", _("Stats"))):
            stack.add_titled(child, name, title)

        header = Adw.HeaderBar()
        switcher = Adw.InlineViewSwitcher(stack=stack)
        header.set_title_widget(switcher)
        # Narrow windows show the current view's name, with the tabs at the bottom.
        heading = Adw.WindowTitle()

        def name_view(*_args):
            heading.set_title(stack.get_page(stack.get_visible_child()).get_title())

        stack.connect("notify::visible-child", name_view)
        name_view()
        menu = Gio.Menu()
        account = Gio.Menu()
        account.append(_("Sign In to Lichess"), "win.sign-in")
        account.append(_("Sign Out"), "win.sign-out")
        menu.append_section(None, account)
        account.append(_("Chess Usernames"), "win.accounts")
        general = Gio.Menu()
        general.append(_("Preferences"), "win.preferences")
        general.append(_("Keyboard Shortcuts"), "win.shortcuts")
        general.append(_("About Zatrikion"), "app.about")
        menu.append_section(None, general)
        more = Gtk.MenuButton(menu_model=menu, primary=True,
                              icon_name="open-menu-symbolic",
                              tooltip_text=_("Main menu"))
        more.update_property([Gtk.AccessibleProperty.LABEL], [_("Main menu")])
        header.pack_end(more)
        view = Adw.ToolbarView(content=stack)
        view.add_top_bar(header)
        self._offline = Adw.Banner(title=_(
            "You are offline. Play Stockfish here, or review your games."))
        view.add_top_bar(self._offline)
        bottom = ds.pad(Adw.InlineViewSwitcher(stack=stack, halign=Gtk.Align.CENTER,
                                               can_shrink=True,
                                               homogeneous=False,
                                               css_classes=["bottom-tabs"]), ds.S2)
        bottom.set_visible(False)
        view.add_bottom_bar(bottom)
        self._navigation.add(Adw.NavigationPage(title=APP_NAME, child=view, tag="main"))
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 640sp"))
        narrow.add_setter(header, "title-widget", heading)
        narrow.add_setter(bottom, "visible", True)
        self.add_breakpoint(narrow)

        for name, handler in (("sign-in", self.sign_in), ("sign-out", self.sign_out),
                              ("accounts", self.show_accounts),
                              ("preferences", self.show_preferences),
                              ("shortcuts", self.show_shortcuts)):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda _a, _p, run=handler: run())
            self.add_action(action)
        self._set_signed_in(False)
        self.connect("close-request", self._closing)
        # A game played elsewhere shows up when you come back to the window.
        self.connect("notify::is-active",
                     lambda *_a: self.is_active() and self.library.check_new())
        self._network_handler = self._network.connect("network-changed",
                                                      self._network_changed)
        self._network_changed()
        GLib.timeout_add_seconds(2, lambda: self.auto_analyze() and False)
        GLib.timeout_add_seconds(3, lambda: self.library.check_new() and False)
        run_async(secret.load, lambda token: token and self._connect(token))
        if not (settings["welcomed"] or settings["lichess_user"]
                or settings["chesscom_user"]):
            self.show_accounts()

    def _network_changed(self, *_args):
        self.online = self._network.get_network_available()
        self._offline.set_revealed(not self.online)
        self.play.set_online(self.online)

    def play_local(self, level, color):
        path = self.engine_path()
        if path and self.engine_allowed():
            key = ("local", GLib.get_monotonic_time())
            sounds.play("start")
            self._push(key, lambda: LocalGame(self, level, color, path))

    def open_two_players(self, variant, control, flip):
        key = ("two", GLib.get_monotonic_time())
        sounds.play("start")
        self._push(key, lambda: TwoPlayerGame(self, variant, control, flip))

    def open_clock(self):
        self._push(("clock",), lambda: ClockPage(self))

    def review_pgn(self, text):
        """Keep a PGN with the other games and review it. True when it opened."""
        if not self.engine_allowed() or not self.engine_path():
            return False
        try:
            record = pgn.record(text)
        except ValueError as error:
            self.toast(str(error))
            return False
        self.store.add([record])
        self.library.reload()
        self.open_review(record["id"])
        review = self._pages[("review", record["id"])]
        if not review.game["analysis"]:
            review.analyze()
        return True

    def toast(self, message):
        self._toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(message)))

    def _closing(self, *_):
        self._network.disconnect(self._network_handler)
        self._events_stop.set()
        if self._events:
            self._events.close()
        self.play.cancel_pending()
        self._auto_stopped = True
        if self.analyzer:
            self.analyzer.stop()
        self.library.close()
        for page in list(self._pages.values()):
            page.close()
        return False

    # Account

    def _set_signed_in(self, signed_in):
        self.lookup_action("sign-in").set_enabled(not signed_in)
        self.lookup_action("sign-out").set_enabled(signed_in)
        self.play.set_signed_in(signed_in)
        self.puzzles.set_signed_in(signed_in)

    def sign_in(self):
        if self._signing_in:
            self._signing_in.set()
        cancelled = self._signing_in = threading.Event()
        self.toast(_("Finish signing in in your browser."))

        def open_url(url):
            on_main(lambda: Gtk.UriLauncher(uri=url).launch(self, None, None))

        def done(token):
            if token:
                if not secret.save(token):
                    self.toast(_("No keyring found. You will need to sign in again next time."))
                self._connect(token)

        run_async(lambda: oauth.authorize(open_url, cancelled), done,
                  lambda error: self.toast(str(error)))

    def _connect(self, token):
        client = Lichess(token)

        def done(account):
            self.lichess = client
            self.account_id = account["id"]
            self.settings["lichess_user"] = (self.settings["lichess_user"]
                                             or account["username"])
            self._set_signed_in(True)
            self.library.refresh_accounts()
            self._events_stop = threading.Event()
            threading.Thread(target=self._listen, args=(client, self._events_stop),
                             daemon=True).start()

        def failed(error):
            if getattr(error, "status", None) == 401:
                secret.clear()
            self.toast(str(error))

        run_async(client.account, done, failed)

    def sign_out(self):
        client, self.lichess, self.account_id = self.lichess, Lichess(), None
        self._events_stop.set()
        if self._events:
            self._events.close()
        secret.clear()
        self.live_games.clear()
        self._set_signed_in(False)
        self._navigation.pop_to_tag("main")
        run_async(client.revoke, failed=lambda error: self.toast(str(error)))

    # Live events

    def _listen(self, client, stop):
        delay = 1
        while not stop.is_set():
            self._events = client.stream_events()
            if stop.is_set():
                break
            try:
                for event in self._events:
                    delay = 1
                    on_main(self._event, event, stop)
            except Exception as error:
                on_main(self.toast, str(error))
                if getattr(error, "status", None) == 401:
                    return
            stop.wait(delay)
            delay = min(delay * 2, 60)

    def _event(self, event, stop):
        if stop.is_set():
            return
        kind, game = event.get("type"), event.get("game", {})
        game_id = game.get("gameId") or game.get("id")
        if kind == "gameStart":
            if game.get("compat", {}).get("board") is False:
                # Too fast to play here, but no engine help while it runs.
                if game.get("speed") != "correspondence":
                    self._browser_game(game_id)
                return
            realtime = game.get("speed") != "correspondence"
            opponent = game.get("opponent", {}).get("username", _("Opponent"))
            self.play.add_game(game_id, opponent, game.get("isMyTurn"))
            if realtime:
                new = game_id not in self.live_games
                self.live_games.add(game_id)
                self._pause_engine()
                if new:
                    if not game.get("hasMoved"):  # not one already under way
                        sounds.play("start")
                    self.play.game_started()
                    self.open_game(game_id)
        elif kind == "gameFinish":
            self.game_finished(game_id)
        elif kind == "challenge":
            self._incoming(event["challenge"])

    def _browser_game(self, game_id):
        """A game being played on lichess.org."""
        if game_id in self.live_games:
            return
        self.live_games.add(game_id)
        self._pause_engine()
        self.play.cancel_pending()
        self._navigation.pop_to_tag("main")  # closes any open analysis

    def _incoming(self, challenge):
        challenger = challenge.get("challenger", {})
        if challenger.get("id") == self.account_id:
            return
        self.toast(_("{name} challenged you. Answer on lichess.org.").format(
            name=challenger.get("name", "?")))

    def game_finished(self, game_id):
        # Correspondence games are not in live_games, only in the Play tab's list.
        if game_id in self.live_games or self.play.has_game(game_id):
            # Give Lichess a moment to file it.
            GLib.timeout_add_seconds(5, lambda: self.library.check_new(True) and False)
        self.live_games.discard(game_id)
        self.play.remove_game(game_id)
        if not self.live_games and self.analyzer:
            self.analyzer.resume()

    def refresh_charts(self):
        """Bring the ratings and stats on screen up to date."""
        self.play.show_ratings()
        if self.stats.get_mapped():
            self.stats.reload()

    def _pause_engine(self):
        if self.analyzer:
            self.analyzer.pause()

    # Background analysis

    def analyzing(self):
        """The running batch, or None."""
        batch = self.analyzer
        return batch if batch and batch.active and not batch.stopped else None

    def analyze(self, ids, workers, first=False):
        """Queue games, starting the engines if they are idle."""
        if self.analyzing():
            self.analyzer.add(ids, first)
        else:
            path = self.engine_path()
            if not path or not ids:
                return
            self.analyzer = BatchAnalyzer(
                self.store, path, self.settings["depth"], workers,
                on_progress=lambda *_a: on_main(self.library.show_progress),
                on_finished=lambda error: on_main(self._analysis_finished, error),
                on_game=lambda game_id: on_main(self._analysis_changed, game_id))
            if self.live_games:
                self.analyzer.pause()
            self.analyzer.start(ids)
        self.library.show_progress()
        self.library.refresh_rows()

    def auto_analyze(self):
        """Quietly review the newest games, on half the chosen engines, then
        the older ones on a single engine."""
        if not (self.settings["auto_analyze"] and not self._auto_stopped
                and find_engine(self.settings["engine_path"])):
            return
        ids = [i for i in self.store.recent_pending(self.settings["auto_count"])
               if i not in self._unreadable]
        if ids:  # new games go ahead of the backlog
            self.analyze(ids, max(1, self.settings["workers"] // 2), first=True)
        elif self.settings["analyze_older"] and not self.analyzing():
            ids = [i for i in self.store.pending() if i not in self._unreadable]
            if ids:
                self.analyze(ids, 1)
                if self.analyzer:
                    self.analyzer.older = True
                    self.library.show_progress()

    def stop_older(self):
        """Stop the slow pass over old games, and only that."""
        if self.analyzing() and self.analyzer.older:
            self.analyzer.stop()
            self.library.show_progress()
            self.library.refresh_rows()

    def stop_analysis(self):
        self._auto_stopped = True  # stays stopped until asked again
        if self.analyzer:
            self.analyzer.stop()
        self.library.show_progress()

    def _analysis_changed(self, game_id):
        self.library.update_row(game_id)
        review = self._pages.get(("review", game_id))
        if review:
            review.refresh()

    def _analysis_finished(self, error):
        if self.analyzer:
            self._unreadable |= self.analyzer.failed
        self.library.show_progress()
        self.library.refresh_rows()
        if self.stats.get_mapped():
            self.stats.reload()
        if error:
            self.toast(error)
        elif not self.analyzing():
            self.auto_analyze()  # on to the older games

    def engine_allowed(self):
        if self.live_games:
            self.toast(_("Finish your live game first. Engine help is not allowed."))
            return False
        return True

    def coach_tool(self):
        """The chosen coach command, or None when the coach is off."""
        chosen = self.settings["coach_tool"]
        return chosen if chosen in coach.available() else None

    def engine_path(self):
        path = find_engine(self.settings["engine_path"])
        if not path:
            self.toast(_("Stockfish not found. Install it, or set its path in Preferences."))
        return path

    # Pages

    def _push(self, key, factory):
        if key not in self._pages:
            self._pages[key] = factory()
        widget = self._pages[key].page
        widget.page_key = key
        if self._navigation.get_visible_page() is not widget:
            self._navigation.pop_to_tag("main")
            self._pages.setdefault(key, factory())
            self._navigation.push(self._pages[key].page)
            self._pages[key].page.page_key = key

    def _popped(self, _view, widget):
        page = self._pages.pop(getattr(widget, "page_key", None), None)
        if page:
            page.close()

    def show_accounts(self):
        self._push(("accounts",), lambda: WelcomePage(self))

    def show_tab(self, name):
        self._navigation.pop_to_tag("main")
        self._stack.set_visible_child_name(name)

    def close_page(self):
        self._navigation.pop()

    def open_practice(self, index):
        if self.engine_allowed():
            mistakes = self.stats.mistakes.data["mistakes"]
            self._push(("practice", index),
                       lambda: PracticePage(self, mistakes, index))

    def open_game(self, game_id):
        self._push(("game", game_id), lambda: LiveGame(self, game_id))

    def open_review(self, game_id, ply=None):
        if self.engine_allowed():
            if self.analyzer:
                self.analyzer.prioritize(game_id)
            key = ("review", game_id)
            self._push(key, lambda: ReviewPage(self, game_id))
            if ply is not None:
                self._pages[key].go(ply)

    def review_lichess_game(self, game_id):
        client, username = self.lichess, self.settings["lichess_user"]

        def done(data):
            record = importer.lichess_record(data, username)
            if not record:
                self.toast(_("This game cannot be analyzed."))
                return
            self.store.add([record])
            self.library.reload()
            self.open_review(record["id"])

        run_async(lambda: client.export_game(game_id), done,
                  lambda error: self.toast(str(error)))

    # Dialogs

    def show_preferences(self):
        dialog = Adw.PreferencesDialog()
        page = Adw.PreferencesPage()
        dialog.add(page)
        accounts = Adw.PreferencesGroup(
            title=_("Accounts"), description=_("Used to import your finished games."))
        for key, title in (("lichess_user", _("Lichess username")),
                           ("chesscom_user", _("Chess.com username"))):
            row = Adw.EntryRow(title=title, text=self.settings[key])
            row.connect("changed", lambda r, k=key: (self.settings.__setitem__(
                k, r.get_text().strip()), self.library.refresh_accounts()))
            accounts.add(row)
        page.add(accounts)

        looks = Adw.PreferencesGroup(title=_("Appearance"))
        themes = ["system", "light", "dark"]
        theme = Adw.ComboRow(title=_("Theme"), model=Gtk.StringList.new(
            [_("Follow the system"), _("Light"), _("Dark")]),
            selected=themes.index(self.settings["theme"]))

        def picked(row, _param):
            self.settings["theme"] = themes[row.get_selected()]
            style.set_theme(themes[row.get_selected()])

        theme.connect("notify::selected", picked)
        looks.add(theme)
        chat = Adw.SwitchRow(title=_("Show chat in Lichess games"),
                             active=self.settings["show_chat"])

        def chat_switched(row, _param):
            self.settings["show_chat"] = row.get_active()
            for shown in self._pages.values():
                if hasattr(shown, "chat"):
                    shown.chat.apply()

        chat.connect("notify::active", chat_switched)
        looks.add(chat)
        sound = Adw.SwitchRow(title=_("Sounds"), active=self.settings["sounds"])

        def sound_switched(row, _param):
            self.settings["sounds"] = sounds.enabled = row.get_active()

        sound.connect("notify::active", sound_switched)
        looks.add(sound)
        page.add(looks)

        engine = Adw.PreferencesGroup(
            title=_("Analysis"),
            description=_("Higher depth is more accurate and much slower."))
        path = Adw.EntryRow(title=_("Stockfish path (empty finds it)"),
                            text=self.settings["engine_path"])
        path.connect("changed", lambda r: self.settings.__setitem__(
            "engine_path", r.get_text().strip()))
        engine.add(path)
        auto = Adw.SwitchRow(title=_("Analyze recent games automatically"),
                             active=self.settings["auto_analyze"])

        def switched(row, _param):
            self.settings["auto_analyze"] = row.get_active()
            if row.get_active():
                self._auto_stopped = False
                self.auto_analyze()
            else:
                self.stop_analysis()

        auto.connect("notify::active", switched)
        engine.add(auto)
        older = Adw.SwitchRow(title=_("Then analyze older games"),
                              subtitle=_("One at a time, while the app is open"),
                              active=self.settings["analyze_older"])

        def older_switched(row, _param):
            self.settings["analyze_older"] = row.get_active()
            if row.get_active():
                self._auto_stopped = False
                self.auto_analyze()
            else:
                self.stop_older()

        older.connect("notify::active", older_switched)
        engine.add(older)
        for key, title, low, high in (("auto_count", _("Recent games to analyze"), 10, 500),
                                      ("depth", _("Depth"), 8, 24),
                                      ("workers", _("Games at a time"), 1, 32)):
            row = Adw.SpinRow.new_with_range(low, high, 1)
            row.set_title(title)
            row.set_value(self.settings[key])
            row.connect("notify::value", lambda r, _p, k=key: self.settings.__setitem__(
                k, int(r.get_value())))
            engine.add(row)
        page.add(engine)
        tools = coach.available()
        group = Adw.PreferencesGroup(title=_("Coach"), description=_(
            "Uses your own account and plan. Your facts are sent online."))
        if tools:
            names = [coach.TOOLS[name] for name in tools]
            chosen = self.settings["coach_tool"]
            row = Adw.ComboRow(title=_("Ask for advice with"),
                               model=Gtk.StringList.new([_("Off")] + names),
                               selected=tools.index(chosen) + 1 if chosen in tools else 0)
            row.connect("notify::selected", lambda r, _p: self.settings.__setitem__(
                "coach_tool", tools[r.get_selected() - 1] if r.get_selected() else ""))
            group.add(row)
        else:
            group.add(Adw.ActionRow(title=_("Claude Code or Codex not found")))
        page.add(group)
        dialog.present(self)

    def show_shortcuts(self):
        dialog = Adw.ShortcutsDialog()
        for title, items in (
                (_("General"), ((_("Preferences"), "<Control>comma"),
                                (_("Keyboard Shortcuts"), "<Control>question"),
                                (_("Quit"), "<Control>q"))),
                (_("Game Review"), ((_("Previous move"), "Left"),
                                    (_("Next move"), "Right"),
                                    (_("First move"), "Home"),
                                    (_("Last move"), "End"))),
                (_("Chess clock"), ((_("I have moved"), "space"),
                                    (_("Pause"), "Escape")))):
            section = Adw.ShortcutsSection(title=title)
            for name, accelerator in items:
                section.add(Adw.ShortcutsItem(title=name, accelerator=accelerator))
            dialog.add(section)
        dialog.present(self)

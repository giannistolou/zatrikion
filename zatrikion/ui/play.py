"""The Play tab: sign in, find an opponent, resume games."""

import datetime
import random

import chess
from gi.repository import Adw, Gtk

from ..core import variants
from ..i18n import _
from . import ds, ratings
from .friends import Friends
from .local2 import ask_two_players
from .names import site_name, speed_name
from .pgnopen import ask_pgn
from .util import on_main, run_async
from .widgets import button, label

# The Board API only pairs random opponents at rapid speed or slower.
# The quick match panel, by speed: minutes and increment.
SEEKS = (("rapid", ((8, 0), (10, 0), (10, 5), (15, 0), (15, 10), (20, 0))),
         ("classical", ((30, 0), (30, 20), (45, 0), (45, 45), (60, 0), (60, 30))),
         ("blitz", ((3, 0), (3, 2), (5, 0), (5, 3))),
         ("bullet", ((1, 0), (2, 1))))
# Lichess closes these to apps, so they join the queue on the website.
IN_BROWSER = ("blitz", "bullet")
CLOCKS = ((3, 0), (3, 2), (5, 0), (5, 3), (10, 0), (10, 5), (15, 10), (30, 0))
WEBSITE = "https://zatrikion.brownbear.gr"


class PlayPage(Gtk.Stack):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self._pending = None  # the open seek or challenge stream
        self._rows = {}

        scroller = ds.column()
        page = scroller.content
        self.add_named(scroller, "main")

        self._signed_in, self._is_online = False, True
        self._logo = Gtk.Image(icon_name="zatrikion-logo", pixel_size=96)
        self._rating_line = label("", "dimmed", xalign=0.5, visible=False)
        self._where = Adw.ToggleGroup(halign=Gtk.Align.CENTER, css_classes=["round"],
                                      margin_top=ds.S3)
        self._where.add(Adw.Toggle(name="online", label=_("Online")))
        self._where.add(Adw.Toggle(name="here", label=_("This Computer")))
        self._where.connect("notify::active-name", lambda *_a: self._show_view())
        page.append(ds.box(self._logo, label(_("Ready to Play?"), "title-1", xalign=0.5,
                                             justify=Gtk.Justification.CENTER),
                           self._rating_line, self._where, gap=ds.S2))

        waiting = Adw.PreferencesGroup(visible=False)
        self._waiting = Adw.ActionRow(title=_("Looking for an opponent"))
        self._waiting.add_prefix(Adw.Spinner())
        self._waiting.add_suffix(button(_("Cancel"), self.cancel_pending,
                                        valign=Gtk.Align.CENTER))
        waiting.add(self._waiting)
        self._waiting_group = waiting
        page.append(waiting)

        quick = Adw.PreferencesGroup()
        # One click for the usual rapid and classical games, the rest in a panel.
        choices = []
        for speed, minutes, increment in (("rapid", 10, 0), ("classical", 30, 0)):
            choices.append(button(f"{speed_name(speed)} {minutes}+{increment}",
                                  lambda m=minutes, i=increment: self._seek(m, i),
                                  "pill", "suggested-action", hexpand=True))
        choices.append(button(_("More"), self._quick_match, "pill", hexpand=True))
        quick.add(ds.row(*choices, gap=ds.S2))
        page.append(quick)

        self._ratings = Adw.PreferencesGroup(title=_("Your ratings"), visible=False)
        self._rating_tiles = None
        self._rating_data = None
        page.append(self._ratings)
        self.connect("map", lambda _widget: self.show_ratings())

        self._ongoing = Adw.PreferencesGroup(title=_("Your games on Lichess"),
                                             visible=False)
        page.append(self._ongoing)

        self._sign_in = Adw.PreferencesGroup(
            title=_("Play on Lichess"),
            description=_("Sign in in your browser to play people online."))
        sign_in = Adw.ButtonRow(title=_("Sign In to Lichess"))
        sign_in.connect("activated", lambda _row: window.sign_in())
        self._sign_in.add(sign_in)
        page.append(self._sign_in)

        computer = Adw.PreferencesGroup(title=_("Lichess computer"))
        self._level = Adw.SpinRow.new_with_range(1, 8, 1)
        self._level.set_title(_("Level"))
        self._level.set_value(3)
        computer.add(self._level)
        self._ai_variant = self._variant_row(computer)
        self._ai_clock = self._clock_row(computer, 4)
        computer.add(self._action(_("Start Game on Lichess"), self._play_computer))
        page.append(computer)

        friend = Adw.PreferencesGroup(title=_("Challenge a Lichess player"))
        self._friend = Adw.EntryRow(title=_("Lichess username"))
        self._friend.connect("entry-activated", lambda _row: self._challenge())
        friend.add(self._friend)
        self._friend_rated = Adw.SwitchRow(title=_("Rated"), active=True)
        friend.add(self._friend_rated)
        self._friend_variant = self._variant_row(friend)
        self._friend_clock = self._clock_row(friend, 4)
        friend.add(self._action(_("Send Challenge"), self._challenge))
        page.append(friend)

        self._friends = Friends(window, self._challenge_friend)
        page.append(self._friends)

        more = Adw.PreferencesGroup(title=_("More on Lichess"))
        for title, path in ((_("Tournaments"), "tournament"), ("Lichess TV", "tv")):
            row = Adw.ActionRow(title=title, subtitle=f"lichess.org/{path}",
                                activatable=True)
            row.add_suffix(Gtk.Image.new_from_icon_name("adw-external-link-symbolic"))
            row.connect("activated", lambda _row, p=path: Gtk.UriLauncher(
                uri=f"https://lichess.org/{p}").launch(window, None, None))
            more.add(row)
        page.append(more)
        self._more = more
        self._online = (quick, computer, friend, self._friends)

        tools = Adw.PreferencesGroup(
            title=_("On this computer"),
            description=_("These work without a connection or an account."))
        for title, subtitle, action, handler in (
                (_("Two players"), _("Pass the computer between turns"), _("Start"),
                 lambda: ask_two_players(window)),
                (_("Chess clock"), _("For a game on a real board"), _("Open"),
                 window.open_clock),
                (_("Analyze a game"), _("Open or paste a PGN"), _("Open PGN"),
                 lambda: ask_pgn(window))):
            row = Adw.ActionRow(title=title, subtitle=subtitle)
            row.add_suffix(button(action, handler, valign=Gtk.Align.CENTER))
            tools.add(row)
        page.append(tools)

        local = Adw.PreferencesGroup(title=_("Play Stockfish"))
        self._local_level = Adw.SpinRow.new_with_range(1, 8, 1)
        self._local_level.set_title(_("Strength"))
        self._local_level.set_value(window.settings["local_level"])
        local.add(self._local_level)
        self._local_color = Adw.ComboRow(title=_("You play"), model=Gtk.StringList.new(
            [_("A random color"), _("White"), _("Black")]))
        local.add(self._local_color)
        local.add(self._action(_("Play Offline"), self._play_local))
        page.append(local)
        self._here = (tools, local)

        page.append(self._about_group())
        self._show_view()
        self._signed_in = False

    def show_ratings(self):
        series = ratings.load_active(self.window)
        # The week moves on even when no new game arrives.
        data = (series, datetime.date.today())
        if data == self._rating_data:
            return
        self._rating_data = data
        if self._rating_tiles:
            self._ratings.remove(self._rating_tiles)
            self._rating_tiles = None
        if series:
            self._rating_tiles = ratings.tiles(series)
            self._ratings.add(self._rating_tiles)
        self._ratings.set_visible(bool(series))
        main = next((e for e in series if (e["source"], e["speed"]) == ("lichess", "rapid")),
                    series[0] if series else None)
        if main:
            self._rating_line.set_label(" ".join((
                site_name(main["source"]), speed_name(main["speed"]),
                str(main["games"][-1][1]))))
        self._rating_line.set_visible(bool(main))

    def _play_local(self):
        level = int(self._local_level.get_value())
        self.window.settings["local_level"] = level
        choice = self._local_color.get_selected()
        color = (random.choice((chess.WHITE, chess.BLACK)) if choice == 0
                 else chess.WHITE if choice == 1 else chess.BLACK)
        self.window.play_local(level, color)

    def set_online(self, online):
        """Offline, only the games on this computer are offered."""
        self._is_online = online
        self._show_view()

    def _show_view(self):
        """Lichess or this computer, whichever the switch says."""
        online = self._is_online and self._where.get_active_name() != "here"
        for group in self._online:
            group.set_visible(online and self._signed_in)
        self._sign_in.set_visible(online and not self._signed_in)
        self._more.set_visible(online)
        self._ongoing.set_visible(online and bool(self._rows))
        for group in self._here:
            group.set_visible(not online)
        self._where.set_visible(self._is_online)

    def _quick_match(self):
        """The panel of time controls. One click starts a game."""
        settings = self.window.settings
        dialog = Adw.Dialog(title=_("Quick Match"), content_width=480)

        def start(minutes, increment, speed):
            dialog.close()
            if speed in IN_BROWSER:
                self.cancel_pending()  # one queue at a time
                Gtk.UriLauncher(
                    uri=f"https://lichess.org/#pool/{minutes}+{increment}").launch(
                        self.window, None, None)
            else:
                self._seek(minutes, increment)

        rated = Adw.SwitchRow(title=_("Rated"), active=settings["quick_rated"])
        rated.connect("notify::active", lambda row, _param: settings.__setitem__(
            "quick_rated", row.get_active()))
        options = Adw.PreferencesGroup()
        options.add(rated)
        body = ds.box(options, gap=ds.S4)
        # Lichess's website queues are always rated.
        always_rated = []

        for speed, clocks in SEEKS:
            grid = Gtk.Grid(column_spacing=ds.S2, row_spacing=ds.S2,
                            column_homogeneous=True)
            columns = 3 if len(clocks) % 3 == 0 else 2
            for index, (minutes, increment) in enumerate(clocks):
                tile = button(f"{minutes}+{increment}",
                              lambda m=minutes, i=increment, v=speed: start(m, i, v))
                tile.add_css_class("title-4")
                grid.attach(tile, index % columns, index // columns, 1, 1)
            title = speed_name(speed)
            if speed in IN_BROWSER:
                title += " · " + _("Always rated, in your browser")
                grid.set_sensitive(settings["quick_rated"])
                always_rated.append(grid)
            body.append(ds.box(label(title, "heading"), grid, gap=ds.S2))

        # Any other time control, rapid or slower.
        custom = Adw.PreferencesGroup()
        more = Adw.ExpanderRow(title=_("Custom time"))
        minutes = Adw.SpinRow.new_with_range(8, 180, 1)
        minutes.set_title(_("Minutes"))
        minutes.set_value(25)
        increment = Adw.SpinRow.new_with_range(0, 180, 1)
        increment.set_title(_("Increment in seconds"))
        for row in (minutes, increment):
            more.add_row(row)
        more.add_row(self._action(_("Start Game"), lambda: start(
            int(minutes.get_value()), int(increment.get_value()), "custom")))
        custom.add(more)
        body.append(custom)

        rated.connect("notify::active", lambda row, _param: [
            grid.set_sensitive(row.get_active()) for grid in always_rated])

        ds.pad(body, ds.S4)
        view = Adw.ToolbarView(content=Gtk.ScrolledWindow(
            child=body, propagate_natural_height=True,
            hscrollbar_policy=Gtk.PolicyType.NEVER))
        view.add_top_bar(Adw.HeaderBar())
        dialog.set_child(view)
        dialog.present(self.window)

    def _clock_row(self, group, selected):
        row = Adw.ComboRow(title=_("Clock"), model=Gtk.StringList.new(
            [f"{m}+{i}" for m, i in CLOCKS]), selected=selected)
        group.add(row)
        return row

    def _variant_row(self, group):
        row = Adw.ComboRow(title=_("Variant"),
                           model=Gtk.StringList.new(list(variants.NAMES.values())))
        group.add(row)
        return row

    def _about_group(self):
        """Where to find the app."""
        links = Adw.PreferencesGroup(title="Brown Bear")
        for title, url in ((_("Website"), WEBSITE),
                           (_("Source Code"), f"{WEBSITE}/codebase")):
            row = Adw.ActionRow(title=title, subtitle=url.removeprefix("https://"),
                                activatable=True)
            row.add_suffix(Gtk.Image.new_from_icon_name("adw-external-link-symbolic"))
            row.connect("activated", lambda _row, u=url: Gtk.UriLauncher(
                uri=u).launch(self.window, None, None))
            links.add(row)
        return links

    def _action(self, title, handler):
        row = Adw.ButtonRow(title=title)
        row.connect("activated", lambda _row: handler())
        return row

    def has_game(self, game_id):
        return game_id in self._rows

    def set_signed_in(self, signed_in):
        self._signed_in = signed_in
        self.set_online(self.window.online)
        if not signed_in:
            self.cancel_pending()
            self._friends.clear()
            for game_id in list(self._rows):
                self.remove_game(game_id)

    def add_game(self, game_id, opponent, my_turn):
        self.remove_game(game_id)
        row = Adw.ActionRow(title=opponent, activatable=True,
                            subtitle=_("Your turn") if my_turn else _("Waiting"),
                            use_markup=False)
        row.add_suffix(Gtk.Image.new_from_icon_name("go-next-symbolic"))
        row.connect("activated", lambda _row: self.window.open_game(game_id))
        self._rows[game_id] = row
        self._ongoing.add(row)
        self._show_view()

    def remove_game(self, game_id):
        row = self._rows.pop(game_id, None)
        if row:
            self._ongoing.remove(row)
        self._show_view()

    # Starting games

    def _wait_on(self, stream, title):
        """Keep a seek or challenge open until it is taken or declined."""
        self.cancel_pending()
        self._pending = stream
        self._waiting.set_title(title)
        self._waiting_group.set_visible(True)

        def read():
            for message in stream:
                if message.get("done") == "declined":
                    on_main(self.window.toast, _("Challenge declined."))

        def finished(_result=None):
            if self._pending is stream:
                self._pending = None
                self._waiting_group.set_visible(False)

        def failed(error):
            finished()
            self.window.toast(str(error))

        run_async(read, finished, failed)

    def cancel_pending(self):
        if self._pending:
            self._pending.close()
            self._pending = None
        self._waiting_group.set_visible(False)

    def game_started(self):
        self.cancel_pending()

    def _seek(self, minutes, increment):
        stream = self.window.lichess.seek(minutes, increment,
                                          self.window.settings["quick_rated"])
        self._wait_on(stream, _("Looking for an opponent")
                      + f" ({minutes}+{increment})")

    def _play_computer(self):
        minutes, increment = CLOCKS[self._ai_clock.get_selected()]
        level = int(self._level.get_value())
        variant = list(variants.NAMES)[self._ai_variant.get_selected()]
        run_async(lambda: self.window.lichess.challenge_ai(
                      level, minutes * 60, increment, variant=variant),
                  failed=lambda error: self.window.toast(str(error)))

    def _challenge(self):
        name = self._friend.get_text().strip()
        if not name:
            self.window.toast(_("Type a Lichess username first."))
            return
        minutes, increment = CLOCKS[self._friend_clock.get_selected()]
        variant = list(variants.NAMES)[self._friend_variant.get_selected()]
        stream = self.window.lichess.challenge_user(
            name, minutes * 60, increment, self._friend_rated.get_active(), variant)
        self._wait_on(stream, _("Waiting for your opponent"))

    def _challenge_friend(self, name):
        self._friend.set_text(name)
        self._challenge()

    def rematch(self, game):
        """The same settings with colours swapped. The other side has to accept."""
        client, clock = self.window.lichess, game["clock"]
        limit = clock["initial"] // 1000 if clock else None
        increment = clock["increment"] // 1000 if clock else None

        def failed(error):
            self.window.toast(str(error))

        if game["level"]:
            run_async(lambda: client.challenge_ai(
                game["level"], limit, increment, game["color"], game["variant"],
                game["fen"], game["days"]), failed=failed)
            return
        if not game["opponent"]:
            return
        if clock:
            self._wait_on(client.challenge_user(
                game["opponent"], limit, increment, game["rated"], game["variant"],
                game["color"], game["fen"]), _("Waiting for your opponent"))
            self.window.toast(_("Rematch offered. It starts when your opponent accepts."))
        else:
            run_async(lambda: client.challenge_days(
                game["opponent"], game["days"], game["rated"], game["variant"],
                game["color"], game["fen"]),
                lambda _result: self.window.toast(_("Rematch offered.")), failed)

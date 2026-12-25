"""The Play tab: sign in, find an opponent, resume games."""

import random

import chess
from gi.repository import Adw, Gtk

from .. import APP_ID

from ..i18n import _
from . import ds
from .util import on_main, run_async
from .widgets import button, label

# The Board API only pairs random opponents at rapid speed or slower.
SEEKS = ((10, 0), (10, 5), (15, 10), (30, 0), (30, 20), (45, 45))
CLOCKS = ((3, 0), (3, 2), (5, 0), (5, 3), (10, 0), (10, 5), (15, 10), (30, 0))


class PlayPage(Gtk.Stack):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self._pending = None  # the open seek or challenge stream
        self._rows = {}

        scroller = ds.column()
        page = scroller.content
        self.add_named(scroller, "main")

        hero_group = Adw.PreferencesGroup()
        hero = ds.box(horizontal=True, gap=ds.S4, css_classes=["hero"])
        hero.append(Gtk.Image(icon_name=APP_ID, pixel_size=72))
        words = ds.box(gap=ds.S1, valign=Gtk.Align.CENTER, hexpand=True)
        words.append(label(_("Ready for a game?"), "title-2"))
        words.append(label(_("Play people on Lichess, or Stockfish on this computer."),
                           "dim"))
        hero.append(words)
        hero_group.add(hero)
        page.append(hero_group)

        waiting = Adw.PreferencesGroup(visible=False)
        self._waiting = Adw.ActionRow(title=_("Looking for an opponent"))
        self._waiting.add_prefix(Adw.Spinner())
        self._waiting.add_suffix(button(_("Cancel"), self.cancel_pending,
                                        valign=Gtk.Align.CENTER))
        waiting.add(self._waiting)
        self._waiting_group = waiting
        page.append(waiting)

        self._ongoing = Adw.PreferencesGroup(title=_("Your games on Lichess"),
                                             visible=False)
        page.append(self._ongoing)

        self._sign_in = Adw.PreferencesGroup(
            title=_("Play on Lichess"),
            description=_("Sign in in your browser to play people online."))
        sign_in = Adw.ButtonRow(title=_("Sign in to Lichess"))
        sign_in.connect("activated", lambda _row: window.sign_in())
        self._sign_in.add(sign_in)
        page.append(self._sign_in)

        random_group = Adw.PreferencesGroup(
            title=_("Random opponent on Lichess"),
            description=_("Lichess pairs third-party apps at rapid speed or slower."))
        self._rated = Adw.SwitchRow(title=_("Rated"), active=False)
        random_group.add(self._rated)
        grid = Gtk.Grid(column_spacing=ds.S2, row_spacing=ds.S2,
                        column_homogeneous=True, margin_top=ds.S3)
        for index, (minutes, increment) in enumerate(SEEKS):
            grid.attach(button(f"{minutes}+{increment}",
                               lambda m=minutes, i=increment: self._seek(m, i), "pill"),
                        index % 3, index // 3, 1, 1)
        random_group.add(grid)
        page.append(random_group)

        computer = Adw.PreferencesGroup(title=_("Lichess computer"))
        self._level = Adw.SpinRow.new_with_range(1, 8, 1)
        self._level.set_title(_("Level"))
        self._level.set_value(3)
        computer.add(self._level)
        self._ai_clock = self._clock_row(computer, 4)
        computer.add(self._action(_("Start game on Lichess"), self._play_computer))
        page.append(computer)

        friend = Adw.PreferencesGroup(title=_("Challenge a Lichess player"))
        self._friend = Adw.EntryRow(title=_("Lichess username"))
        self._friend.connect("entry-activated", lambda _row: self._challenge())
        friend.add(self._friend)
        self._friend_clock = self._clock_row(friend, 4)
        friend.add(self._action(_("Send challenge"), self._challenge))
        page.append(friend)

        daily = Adw.PreferencesGroup(title=_("Correspondence on Lichess"))
        self._days = Adw.SpinRow.new_with_range(1, 14, 1)
        self._days.set_title(_("Days per move"))
        self._days.set_value(3)
        daily.add(self._days)
        daily.add(self._action(_("Post game"), self._correspondence))
        page.append(daily)
        self._online = (random_group, computer, friend, daily)

        local = Adw.PreferencesGroup(
            title=_("On this computer"),
            description=_("Play Stockfish without a connection or an account."))
        self._local_level = Adw.SpinRow.new_with_range(1, 8, 1)
        self._local_level.set_title(_("Strength"))
        self._local_level.set_value(window.settings["local_level"])
        local.add(self._local_level)
        self._local_color = Adw.ComboRow(title=_("You play"), model=Gtk.StringList.new(
            [_("A random colour"), _("White"), _("Black")]))
        local.add(self._local_color)
        local.add(self._action(_("Play offline"), self._play_local))
        page.append(local)
        self._local_group = local
        self._page = page
        self._signed_in = False

    def _play_local(self):
        level = int(self._local_level.get_value())
        self.window.settings["local_level"] = level
        choice = self._local_color.get_selected()
        color = (random.choice((chess.WHITE, chess.BLACK)) if choice == 0
                 else chess.WHITE if choice == 1 else chess.BLACK)
        self.window.play_local(level, color)

    def set_online(self, online):
        """Offline, only the local game is offered."""
        for group in self._online:
            group.set_visible(online and self._signed_in)
        self._sign_in.set_visible(online and not self._signed_in)
        if online == bool(self._local_group.get_parent()):
            self._page.remove(self._local_group)
            if online:
                self._page.append(self._local_group)
            else:  # first thing to reach for
                self._page.insert(self._local_group, 1)

    def _clock_row(self, group, selected):
        row = Adw.ComboRow(title=_("Clock"), model=Gtk.StringList.new(
            [f"{m}+{i}" for m, i in CLOCKS]), selected=selected)
        group.add(row)
        return row

    def _action(self, title, handler):
        row = Adw.ButtonRow(title=title)
        row.connect("activated", lambda _row: handler())
        return row

    def set_signed_in(self, signed_in):
        self._signed_in = signed_in
        self.set_online(self.window.online)
        if not signed_in:
            self.cancel_pending()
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
        self._ongoing.set_visible(True)

    def remove_game(self, game_id):
        row = self._rows.pop(game_id, None)
        if row:
            self._ongoing.remove(row)
        self._ongoing.set_visible(bool(self._rows))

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
        stream = self.window.lichess.seek(minutes, increment, self._rated.get_active())
        self._wait_on(stream, _("Looking for an opponent")
                      + f" ({minutes}+{increment})")

    def _play_computer(self):
        minutes, increment = CLOCKS[self._ai_clock.get_selected()]
        level = int(self._level.get_value())
        run_async(lambda: self.window.lichess.challenge_ai(level, minutes * 60, increment),
                  failed=lambda error: self.window.toast(str(error)))

    def _challenge(self):
        name = self._friend.get_text().strip()
        if not name:
            self.window.toast(_("Type a Lichess username first."))
            return
        minutes, increment = CLOCKS[self._friend_clock.get_selected()]
        stream = self.window.lichess.challenge_user(
            name, minutes * 60, increment, self._rated.get_active())
        self._wait_on(stream, _("Waiting for your opponent"))

    def _correspondence(self):
        days = int(self._days.get_value())
        if days not in (1, 2, 3, 5, 7, 10, 14):
            days = min((1, 2, 3, 5, 7, 10, 14), key=lambda d: abs(d - days))
        rated = self._rated.get_active()
        run_async(lambda: self.window.lichess.seek_correspondence(days, rated),
                  lambda _result: self.window.toast(
                      _("Game posted. It appears here when someone joins.")),
                  lambda error: self.window.toast(str(error)))

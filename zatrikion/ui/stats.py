"""The Stats tab: one set of filters over an overview and the mistakes."""

import datetime
import time

from gi.repository import Adw, Gtk

from ..core import insights, stats
from ..i18n import _, ngettext
from . import ds, ratings
from .charts import LineChart, ResultBar
from .mistakes import PHASE_TITLES, MistakesView
from .names import site_name, speed_name
from .util import on_main, run_async
from .widgets import button, label

SPEEDS = ("", "bullet", "blitz", "rapid", "classical", "correspondence", "daily",
          "computer")
SOURCES = ("", "lichess", "chess.com")
BATCH = 200  # games prepared at a time


class StatsPage(Gtk.Stack):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self._request = 0
        self.add_named(ds.empty_state(
            _("No games yet"), _("Import your games to see your stats."),
            button(_("Go to Games"), lambda: window.show_tab("games"), "pill",
                   "suggested-action")), "empty")

        self.scroller = ds.column()
        content = self.scroller.content
        filters = Adw.WrapBox(child_spacing=ds.S2, line_spacing=ds.S2,
                              justify=Adw.JustifyMode.FILL)
        self._period = self._dropdown(filters, _("Period"), [
            _("All time"), _("Last 30 days"), _("Last 90 days"), _("Last year")])
        self._speed = self._dropdown(filters, _("Time control"), [
            _("All speeds"), _("Bullet"), _("Blitz"), _("Rapid"), _("Classical"),
            _("Correspondence"), _("Daily"), _("Against Stockfish")])
        self._source = self._dropdown(filters, _("Site"),
                                      [_("Both sites"), "Lichess", "Chess.com"])
        self._preparing = ds.box(gap=ds.S2, css_classes=["card", "padded"], visible=False)
        self._preparing_text = label("")
        self._preparing_bar = Gtk.ProgressBar()
        self._preparing_button = button("", self._toggle_preparing, "pill",
                                        halign=Gtk.Align.START)
        for widget in (self._preparing_text, self._preparing_bar, self._preparing_button):
            self._preparing.append(widget)
        content.append(self._preparing)
        self._stopped = False
        content.append(filters)

        views = Adw.ViewStack(vhomogeneous=False)
        self._overview = ds.box(gap=ds.S6)
        self.mistakes = MistakesView(window)
        self.ratings = ratings.RatingsView()
        views.add_titled(self._overview, "overview", _("Overview"))
        views.add_titled(self.ratings, "ratings", _("Ratings"))
        views.add_titled(self.mistakes, "mistakes", _("Mistakes"))
        # Ratings have their own choice of speed and period.
        views.connect("notify::visible-child-name", lambda *_args: filters.set_visible(
            views.get_visible_child_name() != "ratings"))
        self.views = views
        content.append(Adw.InlineViewSwitcher(stack=views, halign=Gtk.Align.CENTER))
        content.append(views)
        self.add_named(self.scroller, "stats")
        self._shown = None
        self.connect("map", lambda _widget: self.reload())

    def _dropdown(self, parent, name, choices):
        widget = Gtk.DropDown.new_from_strings(choices)
        widget.update_property([Gtk.AccessibleProperty.LABEL], [name])
        widget.set_tooltip_text(name)
        widget.connect("notify::selected", lambda *_args: self.reload())
        parent.append(widget)
        return widget

    def reload(self):
        self._request += 1
        request = self._request
        store = self.window.store
        chosen = (stats.PERIODS[self._period.get_selected()],
                  SPEEDS[self._speed.get_selected()],
                  SOURCES[self._source.get_selected()])
        self.ratings.show_data(ratings.load(self.window))
        stopped = self._stopped

        def compute():
            games = store.summaries()
            picked = stats.select(games, *chosen, now_ms=time.time() * 1000)
            return (len(games), stats.compute(picked), insights.compute(picked))

        def work():
            total = store.undigested_count()
            done = 0
            while total and not stopped:
                if request != self._request:  # a newer request carries on
                    return None
                made = store.digest_batch(BATCH)
                if not made:
                    break
                done += made
                if total > BATCH:
                    on_main(self._show_preparing, request, done, total)
                    if done == made:  # the newest games are worth showing at once
                        on_main(self._show, request, compute())
            return compute(), store.undigested_count()

        def finished(result):
            if result is None or request != self._request:
                return
            data, left = result
            self._show(request, data, left)
            self._preparing.set_visible(bool(left) and self._stopped)
            if left and self._stopped:
                self._preparing_text.set_label(ngettext(
                    "Stopped. {n} game is not in these stats yet.",
                    "Stopped. {n} games are not in these stats yet.", left).format(n=left))
                self._preparing_bar.set_visible(False)
                self._preparing_button.set_label(_("Continue"))

        run_async(work, finished, lambda error: self.window.toast(str(error)))

    def _show_preparing(self, request, done, total):
        if request != self._request:
            return
        self._preparing.set_visible(True)
        self._preparing_text.set_label(_(
            "You have a lot of games. Each one is prepared once, newest first: "
            "{done} of {total}.").format(done=min(done, total), total=total))
        self._preparing_bar.set_visible(True)
        self._preparing_bar.set_fraction(min(1, done / total))
        self._preparing_button.set_label(_("Stop"))

    def _toggle_preparing(self):
        self._stopped = not self._stopped
        self.reload()

    def _show(self, request, data, left=1):
        if request != self._request:
            return
        count, overview, mistakes = data
        if not count:
            self.set_visible_child_name("stats" if left else "empty")
            return
        coach = self.window.coach_tool()
        if (overview, mistakes, coach) != self._shown:
            self._shown = (overview, mistakes, coach)
            self._show_overview(overview)
            self.mistakes.show_data(mistakes)
        self.set_visible_child_name("stats")

    # Overview

    def _group(self, title, description=None):
        group = Adw.PreferencesGroup(title=title, description=description)
        self._overview.append(group)
        return group

    def _move_shares(self, title, counts):
        """One bar for each move: how often you choose it."""
        total = sum(n for _move, n in counts)
        grid = Gtk.Grid(column_spacing=ds.S3, row_spacing=ds.S2)
        for row, (move, n) in enumerate(counts):
            share = round(100 * n / total)
            bar = Gtk.ProgressBar(fraction=n / total, hexpand=True,
                                  valign=Gtk.Align.CENTER)
            bar.update_property([Gtk.AccessibleProperty.LABEL], [f"{move} {share}%"])
            name = label(move, "heading", wrap=False)
            name.set_width_chars(5)
            percent = label(f"{share}%", wrap=False, xalign=1)
            percent.set_width_chars(4)
            grid.attach(name, 0, row, 1, 1)
            grid.attach(bar, 1, row, 1, 1)
            grid.attach(percent, 2, row, 1, 1)
        return ds.box(label(title, "dimmed"), grid, gap=ds.S2, css_classes=["card", "padded"])

    def _card(self, group, *children):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["card"])
        for child in children:
            card.append(child)
        group.add(card)

    def _bars(self, title, rows):
        rows = [(name, record) for name, record in rows if sum(record.values())]
        if rows:
            self._card(self._group(title), *[ResultBar(n, r) for n, r in rows])

    def _values(self, title, rows):
        group = self._group(title)
        for name, value in rows:
            row = Adw.ActionRow(title=name, use_markup=False)
            row.add_suffix(label(value, "title-4", wrap=False))
            group.add(row)

    def _chart(self, group, chart):
        chart.set_margin_top(12)
        chart.set_margin_bottom(8)
        chart.set_margin_start(8)
        chart.set_margin_end(8)
        self._card(group, chart)

    def _show_progress(self, data):
        """Say outright whether the person is getting better."""
        title = {"better": _("You are improving"),
                 "worse": _("You have slipped lately"),
                 "steady": _("You are holding steady"),
                 "unknown": _("Not enough games to tell yet")}[data["verdict"]]
        card = ds.box(label(title, "title-1"), gap=ds.S2, css_classes=["card", "padded"])
        for signal in data["signals"]:
            change, games = signal["change"], signal["games"]
            if signal["kind"] == "rating":
                text = _("{speed} rating on {site}: {change} over the last {n} games").format(
                    speed=speed_name(signal["speed"]),
                    site=site_name(signal["source"]), change=f"{change:+d}", n=games)
            elif signal["kind"] == "accuracy":
                text = _("Accuracy: {change} points, last {n} analyzed games against the "
                         "{n} before").format(change=f"{change:+}", n=games)
            else:
                text = _("Blunders per game: {change}, over the same games").format(
                    change=f"{change:+}")
            card.append(label(text))
        self._overview.append(card)

    def _show_openings(self, data):
        moves = []
        if data["first_moves"]:
            moves.append((_("Your first move as White"), data["first_moves"]))
        moves += [(_("Your answer to 1.{move}").format(move=first), replies)
                  for first, replies in data["replies"].items()]
        picks = [(title, data[key], tone) for title, key, tone in (
            (_("Your best opening"), "best_opening", "success"),
            (_("Your hardest opening"), "worst_opening", "error")) if data[key]]
        if moves or picks:
            group = self._group(_("How you open"))
            rows = ds.box(gap=ds.S3)
            if picks:
                tiles = ds.box(horizontal=True, gap=ds.S3, homogeneous=True)
                for title, opening, tone in picks:
                    # xgettext:no-python-format
                    score = _("{score}% score in {games} games").format(
                        score=opening["score"], games=opening["games"])
                    tiles.append(ds.box(
                        label(title, "dimmed", "caption"),
                        label(opening["name"], "title-4"),
                        label(score, "heading", tone),
                        gap=ds.S1, css_classes=["card", "padded"]))
                rows.append(tiles)
            for title, counts in moves:
                rows.append(self._move_shares(title, counts))
            group.add(rows)
        for title, openings in ((_("Openings as White"), data["as_white"]),
                                (_("Openings as Black"), data["as_black"])):
            self._bars(title, [
                (ngettext("{name}, {n} game", "{name}, {n} games",
                         o["games"]).format(name=o["name"], n=o["games"])
                 + ("" if o["accuracy"] is None else
                    # xgettext:no-python-format
                    _(", {a}% accuracy").format(a=o["accuracy"])), o["record"])
                for o in openings])

    def _show_overview(self, data):
        while child := self._overview.get_first_child():
            self._overview.remove(child)
        if not data["games"]:
            self._overview.append(label(_("No games match these filters."), "dimmed"))
            return

        self._show_progress(data["progress"])
        tiles = ds.row()
        for value, caption in ((str(data["games"]), _("games")),
                               (f"{data['score']}%", _("score")),
                               (str(data["analysed"]), _("analyzed"))):
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=["card", "padded"])
            tile.append(label(value, "title-1", xalign=0.5))
            tile.append(label(caption, "dimmed", xalign=0.5))
            tiles.append(tile)
        self._overview.append(tiles)

        self._bars(_("Results"), ((_("All games"), data["total"]),
                                  (_("As White"), data["colours"]["white"]),
                                  (_("As Black"), data["colours"]["black"])))

        for series in data["ratings"][:2]:  # ratings differ per site and speed
            if len(series["points"]) < 2:
                continue
            title = _("{speed} rating on {site}").format(
                speed=speed_name(series["speed"]), site=site_name(series["source"]))
            points = [(datetime.date.fromtimestamp(t / 1000).strftime("%x"), r)
                      for t, r in series["points"]]
            values = [r for _x, r in points]
            back = min(stats.RECENT, len(values) - 1)
            change = values[-1] - values[-1 - back]
            summary = (_("Up {n} over your last {games} games.") if change > 0 else
                       _("Down {n} over your last {games} games.") if change < 0 else
                       _("No change over your last {games} games."))
            group = self._group(title, summary.format(n=abs(change), games=back) + " " + _(
                "Highest {high}, lowest {low}.").format(high=max(values), low=min(values)))
            self._chart(group, LineChart(points, title))

        if len(data["months"]) > 1:
            group = self._group(_("Accuracy by month"))
            points = [(month, value) for month, value, _n in data["months"]]
            self._chart(group, LineChart(points, _("Accuracy by month"), "%"))
            table = Adw.ExpanderRow(title=_("Show as a table"))
            for month, value, count in data["months"]:
                row = Adw.ActionRow(title=month, subtitle=ngettext("{n} game", "{n} games", count).format(n=count))
                row.add_suffix(label(f"{value}%", wrap=False))
                table.add_row(row)
            box = Gtk.ListBox(css_classes=["boxed-list"], margin_top=8,
                              selection_mode=Gtk.SelectionMode.NONE)
            box.append(table)
            group.add(box)

        if data["analysed"]:
            self._values(_("Accuracy by phase"), [
                (PHASE_TITLES[name], "–" if value is None else f"{value}%")
                for name, value in data["phase_accuracy"].items()])
            errors = data["errors_per_game"]
            self._values(_("Errors per game"), (
                (_("Inaccuracies"), str(errors["inaccuracy"])),
                (_("Mistakes"), str(errors["mistake"])),
                (_("Blunders"), str(errors["blunder"]))))

        self._show_openings(data)
        self._bars(_("Against"), (
            (_("Stronger players"), data["opponents"]["stronger"]),
            (_("Similar players"), data["opponents"]["similar"]),
            (_("Weaker players"), data["opponents"]["weaker"])))
        self._bars(_("Time of day"), (
            (_("Morning, 6 to 12"), data["times"]["morning"]),
            (_("Afternoon, 12 to 18"), data["times"]["afternoon"]),
            (_("Evening, 18 to 24"), data["times"]["evening"]),
            (_("Night, 0 to 6"), data["times"]["night"])))
        self._values(_("Clock"), ((_("Games lost on time"), str(data["lost_on_time"])),
                                  (_("Games won on time"), str(data["won_on_time"]))))

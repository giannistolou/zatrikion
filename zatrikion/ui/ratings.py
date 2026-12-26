"""Ratings: the tiles on the Play tab and the Ratings view in Stats."""

import datetime
import time

from gi.repository import Adw, Gtk

from ..core import ratings
from ..i18n import _, ngettext
from . import ds
from .charts import LineChart
from .names import site_name, speed_name
from .widgets import label


def load(window):
    accounts = [(source, window.settings[key].strip()) for source, key in (
        ("lichess", "lichess_user"), ("chess.com", "chesscom_user"))
        if window.settings[key].strip()]
    saved = window.settings["lichess_ratings"]  # {username: {speed: rating}}
    live = saved.get(window.settings["lichess_user"].strip().lower(), {})
    return ratings.after_each_game(ratings.series(window.store.rated(accounts)), live)


def load_active(window):
    return ratings.active(load(window), time.time() * 1000)


def _date(played):
    return datetime.date.fromtimestamp(played / 1000).strftime("%x")


def _change(value):
    """A rating change, told by arrow as well as colour."""
    if not value:
        return label(_("No change"), "dim", wrap=False, xalign=1)
    return label(f"{'▲' if value > 0 else '▼'} {abs(value)}", "heading",
                 "success" if value > 0 else "error", wrap=False, xalign=1)


def _tile(caption, value, *below):
    return ds.box(label(caption, "dim", "caption"), label(value, "title-1"), *below,
                  gap=ds.S1, css_classes=["tile"], hexpand=True)


def tiles(series):
    """For each site, the rating at every speed and how the week moved it."""
    content = ds.box(gap=ds.S2)
    for source in dict.fromkeys(s["source"] for s in series):
        content.append(label(site_name(source), "dim", "caption"))
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                           min_children_per_line=2, max_children_per_line=3,
                           column_spacing=ds.S3, row_spacing=ds.S3)
        for entry in (s for s in series if s["source"] == source):
            week = ratings.change(entry["games"], 7, time.time() * 1000)
            below = ds.box(_change(week["change"]), label(_("7 days"), "dim"),
                           horizontal=True, gap=ds.S2)
            flow.append(_tile(speed_name(entry["speed"]), str(entry["games"][-1][1]),
                              below))
        content.append(flow)
    return content


class RatingsView(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=ds.S6)
        self._series = []
        self._chosen = None  # (source, speed)
        self._shown = None

    def show_data(self, series):
        self._series = series
        if not any((s["source"], s["speed"]) == self._chosen for s in series):
            most = max(series, key=lambda s: len(s["games"]), default=None)
            self._chosen = most and (most["source"], most["speed"])
        if (series, self._chosen) != self._shown:
            self._render()

    def _choose(self, index):
        entry = self._series[index]
        chosen = (entry["source"], entry["speed"])
        if chosen != self._chosen:
            self._chosen = chosen
            self._render()

    def _selector(self):
        names = [f"{site_name(s['source'])} {speed_name(s['speed'])}" for s in self._series]
        keys = [(s["source"], s["speed"]) for s in self._series]
        selected = keys.index(self._chosen)
        if len(names) > 4:  # too many to sit side by side
            widget = Gtk.DropDown.new_from_strings(names)
            widget.set_selected(selected)
            widget.set_halign(Gtk.Align.CENTER)
            widget.connect("notify::selected",
                           lambda w, _p: self._choose(w.get_selected()))
        else:
            widget = Adw.ToggleGroup(halign=Gtk.Align.CENTER, css_classes=["pills"])
            for name in names:
                widget.add(Adw.Toggle(label=name))
            widget.set_active(selected)
            widget.connect("notify::active", lambda w, _p: self._choose(w.get_active()))
        widget.update_property([Gtk.AccessibleProperty.LABEL], [_("Time control")])
        return widget

    def _render(self):
        self._shown = (self._series, self._chosen)
        while child := self.get_first_child():
            self.remove(child)
        if not self._series:
            self.append(label(_("No rated games yet. Add your username and import."),
                              "dim"))
            return
        entry = next(s for s in self._series
                     if (s["source"], s["speed"]) == self._chosen)
        games, now = entry["games"], time.time() * 1000
        self.append(self._selector())

        high = max(games, key=lambda g: g[1])
        low = min(games, key=lambda g: g[1])
        self.append(ds.box(
            _tile(_("Now"), str(games[-1][1])),
            _tile(_("Highest, {date}").format(date=_date(high[0])), str(high[1])),
            _tile(_("Lowest, {date}").format(date=_date(low[0])), str(low[1])),
            horizontal=True, gap=ds.S3, homogeneous=True))

        recent = [g for g in games if g[0] >= now - 90 * ratings.DAY_MS]
        title = _("Last 90 days")
        if len(recent) < 2:
            recent, title = games, _("All games")
        if len(recent) > 1:
            group = Adw.PreferencesGroup(title=title)
            chart = LineChart([(_date(g[0]), g[1]) for g in recent], title)
            ds.pad(chart, ds.S2)
            card = ds.box(chart, css_classes=["card"])
            group.add(card)
            self.append(group)

        grid = Gtk.Grid(column_spacing=ds.S4, row_spacing=ds.S4,
                        column_homogeneous=True)
        ds.pad(grid, ds.S4)
        for column, name in enumerate((_("Period"), _("Rating"), _("Games"), _("Score"))):
            grid.attach(label(name, "dim", wrap=False, xalign=0 if not column else 1),
                        column, 0, 1, 1)
        names = (_("7 days"), _("30 days"), _("90 days"), _("1 year"))
        for row, (name, days) in enumerate(zip(names, ratings.PERIODS), 1):
            data = ratings.change(games, days, now)
            grid.attach(label(name, wrap=False), 0, row, 1, 1)
            grid.attach(_change(data["change"]), 1, row, 1, 1)
            grid.attach(label(str(data["games"]), wrap=False, xalign=1), 2, row, 1, 1)
            grid.attach(label("–" if data["score"] is None else f"{data['score']}%",
                              wrap=False, xalign=1), 3, row, 1, 1)
        group = Adw.PreferencesGroup(title=_("Change"))
        group.add(ds.box(grid, css_classes=["card"]))
        self.append(group)

        found = ratings.milestones(games)
        rows = []
        if win := found["best_win"]:
            rows.append((_("Best win"), _("Against {rating}, {date}").format(
                rating=win[3], date=_date(win[0]))))
        rows.append((_("Longest winning streak"), ngettext(
            "{n} game", "{n} games", found["streak"]).format(n=found["streak"])))
        if found["best_month"]:
            (year, month), gain = found["best_month"]
            rows.append((_("Best month"),
                         f"{datetime.date(year, month, 1).strftime('%m/%Y')}, +{gain}"))
        rows.append((_("To reach {rating}").format(rating=found["goal"]), ngettext(
            "{n} point", "{n} points", found["to_goal"]).format(n=found["to_goal"])))
        group = Adw.PreferencesGroup(title=_("Milestones"))
        for name, value in rows:
            row = Adw.ActionRow(title=name)
            row.add_suffix(label(value, wrap=False))
            group.add(row)
        self.append(group)

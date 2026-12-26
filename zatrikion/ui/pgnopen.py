"""Open, paste and save PGN."""

from gi.repository import Adw, Gio, GLib, Gtk

from ..i18n import _
from . import ds
from .widgets import button, label

LIMIT = 2_000_000  # bytes; far more than one game needs


def ask_pgn(window):
    text = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, monospace=True,
                        accepts_tab=False, top_margin=8, bottom_margin=8,
                        left_margin=8, right_margin=8)
    text.update_property([Gtk.AccessibleProperty.LABEL], ["PGN"])
    buffer = text.get_buffer()
    dialog = Adw.Dialog(title=_("Analyze a game"), content_width=520)

    def open_file():
        chooser = Gtk.FileDialog(title=_("Open PGN"))

        def chosen(_chooser, result):
            try:
                file = chooser.open_finish(result)
            except GLib.Error:
                return  # cancelled
            try:
                stream = file.read(None)
                data = stream.read_bytes(LIMIT, None).get_data()
                stream.close(None)
            except GLib.Error as error:
                window.toast(error.message)
                return
            buffer.set_text(data.decode("utf-8", errors="replace").replace("\0", ""))

        chooser.open(window, None, chosen)

    def paste():
        def pasted(clipboard, result):
            try:
                value = clipboard.read_text_finish(result)
            except GLib.Error:
                return
            if value:
                buffer.set_text(value)

        window.get_clipboard().read_text_async(None, pasted)

    def review():
        value = buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)
        if window.review_pgn(value):
            dialog.close()

    buttons = ds.box(button(_("Open File…"), open_file), button(_("Paste"), paste),
                     horizontal=True, gap=ds.S2)
    body = ds.pad(ds.box(
        Gtk.ScrolledWindow(child=text, min_content_height=220, css_classes=["card"]),
        buttons,
        button(_("Analyze with Stockfish"), review, "pill", "suggested-action"),
        label(_("Analyzed games are saved under Games."), "dimmed", "caption"),
        gap=ds.S3), ds.S5)
    view = Adw.ToolbarView(content=body)
    view.add_top_bar(Adw.HeaderBar())
    dialog.set_child(view)
    dialog.present(window)


def save_pgn(window, pgn):
    chooser = Gtk.FileDialog(title=_("Export PGN"), initial_name="game.pgn")

    def chosen(_chooser, result):
        try:
            file = chooser.save_finish(result)
        except GLib.Error:
            return  # cancelled
        try:
            file.replace_contents((pgn + "\n").encode(), None, False,
                                  Gio.FileCreateFlags.NONE, None)
        except GLib.Error as error:
            window.toast(error.message)

    chooser.save(window, None, chosen)

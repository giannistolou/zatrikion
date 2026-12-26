"""The little CSS that libadwaita has no widget or style class for.

Only chess things are styled here. Colors come from libadwaita's variables and
font sizes are relative, so dark style, high contrast, large text and the system
accent color all apply.
"""

from gi.repository import Adw, Gdk, Gtk

_CSS = """
.padded { padding: 12px; }

/* four tabs must fit a 360px window, in Greek too */
.bottom-tabs toggle-group > toggle { padding: 0; }

/* The games list: won, drawn or lost */
.square { min-width: 3em; min-height: 3em; border-radius: 6px; font-weight: bold;
  background: color-mix(in srgb, currentColor 8%, transparent); }
.square.win { background: color-mix(in srgb, var(--success-color) 18%, transparent);
  color: var(--success-color); }
.square.loss { background: color-mix(in srgb, var(--error-color) 18%, transparent);
  color: var(--error-color); }

/* Player cards, clocks and moves */
.player { padding: 9px 12px; border: 2px solid transparent; }
.player.turn { border-color: var(--accent-color); }
.clock { padding: 3px 9px; border-radius: 6px;
  background: color-mix(in srgb, currentColor 8%, transparent); }
.clock.running, button.clockface.running {
  background-color: var(--accent-bg-color); color: var(--accent-fg-color); }
button.clockface { min-height: 220px; }
.face-time { font-size: 400%; font-weight: bold; }
button.move { padding: 0 6px; min-height: 2em; }
button.move.current {
  background: color-mix(in srgb, var(--accent-bg-color) 25%, transparent); }

/* Move quality: white text on fills dark enough for it */
.badge { min-width: 2.2em; min-height: 2.2em; border-radius: 9999px; color: #FFFFFF;
  font-weight: bold; font-size: 75%; }
.badge-brilliant { background: #13807A; }  .badge-great { background: #2A6FB0; }
.badge-best { background: #278445; }       .badge-excellent { background: #3F7A2E; }
.badge-good { background: #5E6E48; }       .badge-inaccuracy { background: #8A6000; }
.badge-mistake { background: #A9520C; }    .badge-miss { background: #9A4C8C; }
.badge-blunder { background: #B6322B; }

.card.good { background: color-mix(in srgb, var(--success-color) 18%, transparent); }
.card.bad { background: color-mix(in srgb, var(--error-color) 18%, transparent); }

/* Over the board, so it has to be opaque */
.result-card { background: var(--dialog-bg-color); color: var(--dialog-fg-color);
  border-radius: 12px; padding: 24px;
  border: 1px solid var(--border-color); }
"""

SCHEMES = {"system": Adw.ColorScheme.DEFAULT, "light": Adw.ColorScheme.FORCE_LIGHT,
           "dark": Adw.ColorScheme.FORCE_DARK}


def set_theme(name):
    Adw.StyleManager.get_default().set_color_scheme(SCHEMES.get(name, SCHEMES["system"]))


def accent():
    """The system accent color, for drawings."""
    manager = Adw.StyleManager.get_default()
    color = manager.get_accent_color().to_standalone_rgba(manager.get_dark())
    return color.red, color.green, color.blue


def status(color):
    """A libadwaita palette color that reads on the current background."""
    color = color.to_standalone_rgba(Adw.StyleManager.get_default().get_dark())
    return color.red, color.green, color.blue


def rgb(hex_colour):
    return tuple(int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5))


def install():
    provider = Gtk.CssProvider()
    provider.load_from_string(_CSS)
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

"""Brown Bear design tokens on top of libadwaita.

Colour roles, fonts and corner sizes come from the Brown Bear design system.
GNOME guidelines decide layout, controls and icons.
"""

import os

from gi.repository import Adw, Gdk, Gtk, PangoCairo

LIGHT = {
    "surface": "#FFFFFF", "surface_container": "#F9F0EB",
    "surface_container_high": "#F0E5DF", "outline_variant": "#EAE1DC",
    "on_surface": "#24170F", "on_surface_variant": "#745E50",
    "primary": "#6A462F", "on_primary": "#FFFFFF", "primary_container": "#FFE5D6",
    "on_primary_container": "#4B2912", "accent": "#E9A93C", "on_accent": "#2C1B00",
    "primary_hover": "#56331D", "primary_outline": "#9B806F",
    "focus": "#C68800", "success": "#278445", "danger": "#B6322B",
    "success_container": "#DCF7E1", "on_success_container": "#144623",
    "danger_container": "#FFE9E5", "on_danger_container": "#6C1612",
}
DARK = {
    "surface": "#180F0A", "surface_container": "#231913",
    "surface_container_high": "#2E241E", "outline_variant": "#352B26",
    "on_surface": "#F5ECE7", "on_surface_variant": "#C1A899",
    "primary": "#C49B81", "on_primary": "#211209", "primary_container": "#4B2912",
    "on_primary_container": "#FFD4BA", "accent": "#E9A93C", "on_accent": "#2C1B00",
    "primary_hover": "#D8AE94", "primary_outline": "#866B5B",
    "focus": "#E9A93C", "success": "#62BB78", "danger": "#F66E60",
    "success_container": "#1A3520", "on_success_container": "#B9EEC2",
    "danger_container": "#47211C", "on_danger_container": "#FFD2CB",
}

_CSS = """
:root {{
  --window-bg-color: {surface};            --window-fg-color: {on_surface};
  --view-bg-color: {surface};              --view-fg-color: {on_surface};
  --headerbar-bg-color: {surface};         --headerbar-fg-color: {on_surface};
  --headerbar-backdrop-color: {surface};   --headerbar-shade-color: transparent;
  --card-bg-color: {surface_container};    --card-fg-color: {on_surface};
  --card-shade-color: {outline_variant};
  --dialog-bg-color: {surface};            --dialog-fg-color: {on_surface};
  --popover-bg-color: {surface_container}; --popover-fg-color: {on_surface};
  --accent-bg-color: {primary};            --accent-fg-color: {on_primary};
  --accent-color: {primary};
  --success-color: {success};              --error-color: {danger};
}}
button.clockface {{ border-radius: 28px; background: {surface_container};
  color: {on_surface}; min-height: 220px; }}
button.clockface.running {{ background: {primary}; color: {on_primary}; }}
.face-time {{ font-family: Literata, serif; font-weight: 600; font-size: 56px; }}
window {{ font-family: Commissioner, "Adwaita Sans", sans-serif; font-size: 15px; }}

/* Type: Literata for headings, Commissioner for the rest */
.title-1, .title-2, .title-3, .title-4, .clock, .wordmark,
preferencesgroup .heading, statuspage .title {{
  font-family: Literata, serif; font-weight: 600; letter-spacing: -0.01em;
}}
.title-1 {{ font-size: 28px; }}  .title-2 {{ font-size: 22px; }}
.title-3 {{ font-size: 19px; }}  .title-4 {{ font-size: 16px; }}
.wordmark {{ font-size: 17px; }}
preferencesgroup .heading {{ font-size: 17px; }}
.caption {{ font-size: 13px; }}
.dim {{ color: {on_surface_variant}; }}

/* Navigation: hairline under the bar, segmented control for the tabs */
headerbar {{ min-height: 56px; box-shadow: inset 0 -1px {outline_variant}; }}
inline-view-switcher {{ background: none; }}
inline-view-switcher toggle-group {{ background: {surface_container};
  border-radius: 9999px; padding: 4px; --toggle-group-radius: 9999px; }}
inline-view-switcher toggle-group > toggle {{ border-radius: 9999px; min-height: 32px;
  padding: 0 12px; font-size: 13px; font-weight: 600; }}
inline-view-switcher toggle-group > toggle:checked {{ background: {surface};
  box-shadow: inset 0 0 0 1px {outline_variant}; }}
/* four tabs must fit a 360px window, in Greek too */
inline-view-switcher.bottom-tabs toggle-group > toggle {{ padding: 0; }}
inline-view-switcher toggle-group > separator {{ background: transparent; }}

toggle-group.pills {{ background: {surface_container}; border-radius: 9999px;
  padding: 4px; --toggle-group-radius: 9999px; }}
toggle-group.pills > toggle {{ border-radius: 9999px; min-height: 32px; padding: 0 12px;
  font-size: 13px; font-weight: 600; }}
toggle-group.pills > toggle:checked {{ background: {surface};
  box-shadow: inset 0 0 0 1px {outline_variant}; }}
toggle-group.pills > separator {{ background: transparent; }}

/* Buttons: pills. Action = primary fill, secondary = outline, small = 40px */
button.text-button, button.image-text-button {{ border-radius: 9999px;
  min-height: 40px; padding: 0 16px; font-weight: 600; }}
button.pill {{ min-height: 48px; padding: 0 24px; border-radius: 9999px;
  background: transparent; color: {primary}; font-weight: 600;
  box-shadow: inset 0 0 0 1px {primary_outline}; }}
button.pill:hover {{ background: alpha({primary}, 0.08); }}
button.pill.suggested-action, button.suggested-action {{
  background: {primary}; color: {on_primary}; box-shadow: none; }}
button.pill.suggested-action:hover, button.suggested-action:hover {{
  background: {primary_hover}; }}
button.pill.destructive-action {{ background: transparent; color: {danger};
  box-shadow: inset 0 0 0 1px {danger}; }}
button.pill.flat {{ box-shadow: none; }}
button.circular {{ background: {surface}; color: {on_surface};
  box-shadow: inset 0 0 0 1px {outline_variant}; }}
button.circular.suggested-action {{ background: {primary}; color: {on_primary};
  box-shadow: none; }}

/* Fields and chips */
entry, searchentry {{ min-height: 48px; border-radius: 12px; }}
dropdown > button {{ min-height: 40px; border-radius: 9999px; background: transparent;
  box-shadow: inset 0 0 0 1px {outline_variant}; }}

/* Surfaces: fills separate, never shadows */
.card, .boxed-list, .tile, .hero {{ box-shadow: none; }}
.boxed-list, .card {{ border-radius: 20px; }}
.boxed-list > row, row.entry, row.button {{ min-height: 56px; }}
.boxed-list > row:first-child {{ border-radius: 20px 20px 0 0; }}
.boxed-list > row:last-child {{ border-radius: 0 0 20px 20px; }}
.boxed-list > row:only-child {{ border-radius: 20px; }}
.tile {{ background: {surface_container}; border-radius: 28px; padding: 24px; }}
.hero {{ background: {accent}; color: {on_accent}; border-radius: 28px; padding: 24px; }}
.hero .dim {{ color: {on_accent}; }}
.panel {{ background: {surface_container}; border-radius: 28px; }}
.panel .card, .panel .boxed-list, .panel .tile {{ background: {surface};
  border-radius: 20px; }}
.panel .tile {{ padding: 16px; }}
.feedback {{ border-radius: 20px; padding: 16px; background: {surface_container}; }}
.panel .feedback {{ background: {surface}; }}
.feedback.good, .panel .feedback.good {{ background: {success_container};
  color: {on_success_container}; }}
.feedback.bad, .panel .feedback.bad {{ background: {danger_container};
  color: {on_danger_container}; }}

/* List item: 48px square, corner 12 */
.square {{ min-width: 48px; min-height: 48px; border-radius: 12px; font-weight: 700;
  background: {surface}; }}
.square.win {{ background: {success_container}; color: {on_success_container}; }}
.square.loss {{ background: {danger_container}; color: {on_danger_container}; }}

/* Chess pieces of the system */
.player {{ background: {surface_container}; border-radius: 20px; padding: 12px 16px;
  border: 2px solid transparent; }}
.player.turn {{ border-color: {accent}; }}
.player-name {{ font-weight: 700; font-size: 16px; }}
.rating {{ font-family: Literata, serif; font-weight: 700; font-size: 15px;
  font-feature-settings: "tnum"; padding: 0 12px; min-height: 24px; border-radius: 9999px;
  background: {accent}; color: {on_accent}; }}
.clock {{ font-size: 24px; font-feature-settings: "tnum"; padding: 4px 12px;
  border-radius: 12px; background: {surface}; }}
.clock.running {{ background: {primary}; color: {on_primary}; }}
.move {{ padding: 0 8px; min-height: 32px; border-radius: 8px; }}
.move.current {{ background: {primary_container}; color: {on_primary_container}; }}
.badge {{ min-width: 24px; min-height: 24px; border-radius: 9999px; color: #FFFFFF;
  font-weight: 700; font-size: 11px; }}
.badge-brilliant {{ background: #13807A; }}  .badge-great {{ background: #2A6FB0; }}
.badge-best {{ background: #278445; }}       .badge-excellent {{ background: #4E8F3A; }}
.badge-good {{ background: #6F7F58; }}       .badge-inaccuracy {{ background: #9A6B00; }}
.badge-mistake {{ background: #B85A0E; }}    .badge-miss {{ background: #9A4C8C; }}
.badge-blunder {{ background: #B6322B; }}
.result-card {{ background: {surface}; border-radius: 28px; padding: 32px;
  border: 1px solid {outline_variant}; }}
*:focus-visible {{ outline-color: {focus}; outline-width: 2px; }}
"""

_provider = Gtk.CssProvider()


def palette():
    return DARK if Adw.StyleManager.get_default().get_dark() else LIGHT


SCHEMES = {"system": Adw.ColorScheme.DEFAULT, "light": Adw.ColorScheme.FORCE_LIGHT,
           "dark": Adw.ColorScheme.FORCE_DARK}


def set_theme(name):
    Adw.StyleManager.get_default().set_color_scheme(SCHEMES.get(name, SCHEMES["system"]))


def rgb(hex_colour):
    return tuple(int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _reload(*_):
    _provider.load_from_string(_CSS.format(**palette()))


def install(fonts_dir):
    if os.path.isdir(fonts_dir):
        font_map = PangoCairo.FontMap.get_default()
        for name in os.listdir(fonts_dir):
            if name.endswith(".ttf") and hasattr(font_map, "add_font_file"):
                font_map.add_font_file(os.path.join(fonts_dir, name))
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(), _provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    Adw.StyleManager.get_default().connect("notify::dark", _reload)
    _reload()

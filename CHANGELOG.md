# Changelog

All notable changes to Zatrikion are listed here. Versions follow [Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-12-26

The app now follows GNOME style, with stock libadwaita instead of a custom theme ([#1](https://github.com/giannistolou/zatrikion/issues/1)).

### Added

- Your rating for each mode on the Play tab, and a Ratings view in Stats.
- One-click Rapid 10+0 and Classical 30+0 buttons, and a More button that opens a Quick Match panel with further time controls and a custom one. Blitz and bullet open on lichess.org, where they are always rated, and engine help stays off while they are played.
- Sounds when a game starts and ends. Preferences → Sounds turns all sounds off.
- A contact email, zatrikion@brownbear.gr, under Support Questions in the About dialog.
- After the recent games, older ones are analyzed one at a time in the background. Preferences → Then analyze older games turns this off.
- A Stop button while stats for older games are being prepared.
- A Play page that opens with the logo, your rating and an Online / This Computer switch, with links to the website and source code at the bottom.

### Changed

- The website has a new landing page in GNOME style, with a screenshot carousel and boxed lists.
- Colors, fonts, buttons, switchers, entries and lists are libadwaita's own, so the system accent color and font apply.
- Icons are GNOME symbolic icons.
- Empty screens use the standard status page.
- The header bar no longer shows the logo and app name. In narrow windows it shows the current view's name.
- Stats for each game are saved once and older games are prepared in batches, so thousands of games stay fast.
- Ratings and stats refresh after each game and every 15 minutes.
- Games you start on Lichess are rated by default.
- Button labels use title case, and the English text uses US spelling.
- The side panel next to the board widens when its content needs it.

### Removed

- Posting new correspondence games on Lichess. Games you already have still show on the Play page.
- The orange banner on the Play page.
- The bundled Literata, Commissioner and JetBrains Mono fonts, and the Lucide icons.

### Fixed

- Large Text now applies to the app's text, including charts and the evaluation bar.
- Move badges on the board, such as ✗ for a miss, no longer show as an empty box.
- High Contrast is no longer overridden by custom colors and borders.

## [0.1.0] - 2026-12-25

First release.

[0.2.0]: https://github.com/giannistolou/zatrikion/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/giannistolou/zatrikion/releases/tag/v0.1.0

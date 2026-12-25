# Zatrikion

**Play, then see where it went wrong.** A GNOME chess app for Lichess play, puzzles and game review with Stockfish on your own computer.

*Zatrikion* (ζατρίκιον) is the Byzantine Greek word for chess.

![Reviewing a game](docs/screenshots/review.png)

<sub>Screenshots use made-up players and ratings, replaying a famous game from 1858.</sub>

## Why

Lichess and Chess.com are great in a browser. Zatrikion is for people who would rather have a native app that feels at home on GNOME, keeps their games on their own machine and turns their mistakes into practice.

## What it does

- Play on Lichess: rapid and slower games against people, the Lichess computer, or a friend
- Play Lichess variants against a friend or the Lichess computer, chat with your opponent and ask for a rematch. Chat can be hidden or muted
- See which friends are online and challenge them
- Solve Lichess puzzles, by theme if you like
- Two players on one computer, or a chess clock for a real board
- Open or paste a PGN to review it, and export games as PGN
- Import finished standard games from Lichess and Chess.com, and pick up new ones every 15 minutes and when you come back to the app
- Review them with Stockfish: best moves, mistakes, blunders and why
- Try your own move during a review and watch the evaluation change
- See stats across your games and practise positions from your own mistakes
- Play Stockfish offline
- Sounds for moves, captures and check, which you can switch off
- Light and dark theme, and a narrow layout
- English and Greek, following your system language

![Home](docs/screenshots/play.png)

## Accounts

| | Lichess | Chess.com |
| --- | --- | --- |
| Add your username to import games | yes | yes |
| Sign in | yes, in your browser (OAuth with PKCE) | no |
| Play games | rapid and slower; blitz against a friend or the computer | no |
| Puzzles | yes | no |

Chess.com only offers a public, read-only API, so Zatrikion can read your finished games there but cannot sign you in or play.

**Fair play:** engine help is switched off while a real-time Lichess game is running. Never use Zatrikion to get help in an ongoing game, including correspondence.

## Install

Packages are attached to each [release](https://github.com/giannistolou/zatrikion/releases). Zatrikion is not on Flathub.

**AppImage** (x86_64, includes Stockfish)

```sh
chmod +x Zatrikion-*.AppImage
./Zatrikion-*.AppImage
```

If it says FUSE is missing, run it with `--appimage-extract-and-run`.

**Ubuntu 25.10 or newer** (deb). Older releases, including Debian 13 and Ubuntu 24.04, have a libadwaita that is too old: use the AppImage there.

```sh
sudo apt install ./zatrikion_*_all.deb
```

**Fedora** (RPM)

```sh
sudo dnf install ./zatrikion-*.noarch.rpm
```

**From source.** You need Python 3.11+, GTK 4, libadwaita 1.8+, PyGObject, pycairo, librsvg, libsecret, Stockfish and gettext (for Greek).

```sh
git clone https://github.com/giannistolou/zatrikion
cd zatrikion
./run.sh         # creates .venv and installs python-chess the first time
./install.sh     # optional: add it to the app grid
```

## Privacy

- Games, analysis and settings stay on your computer.
- The Lichess sign-in token is kept in the system keyring.
- The app talks to `lichess.org` and `api.chess.com`. It has no telemetry. Chat messages you type are sent to Lichess.
- The optional coach is off by default. If you turn it on, it sends facts about your mistakes to Anthropic or OpenAI through your own Claude Code or Codex. It asks first.

## Development

```sh
./run.sh                              # once, to create .venv
make check PYTHON=.venv/bin/python    # tests, desktop file and metainfo
```

`make check` also needs `desktop-file-utils` and `appstream`.

| Folder | What is in it |
| --- | --- |
| `zatrikion/core` | Lichess and Chess.com clients, analysis, storage. No GTK |
| `zatrikion/ui` | GTK 4 and libadwaita screens |
| `data` | Icons, fonts, desktop file, metainfo |
| `packaging` | deb, AppImage and RPM build files |
| `website` | The landing page, built with Astro. `npm ci && npm run dev` |
| `.github/workflows` | Tests and packages on every push to `main`; a release when the version is new |

To release, set the version in `zatrikion/__init__.py`, `packaging/zatrikion.spec` and the metainfo file, then push to `main`. GitHub builds the packages and publishes the release.

## Translations

The app follows your system language. To try Greek: `LANGUAGE=el ./run.sh`.

Translations are in `po/`. After changing any text, run `make pot`, translate the new entries, then `make check`. To add a language, run `msginit -l <code> -i po/zatrikion.pot -o po/<code>.po`.

## AI disclosure

Zatrikion was built with a lot of help from AI tools. That covers the application code, tests, documentation (including this file), packaging and the Greek translation.

## Licence and credits

Zatrikion is free software under the [GPL-3.0-or-later](LICENSE).

- [python-chess](https://github.com/niklasf/python-chess) (GPL-3.0-or-later), including the cburnett piece drawings
- [Stockfish](https://stockfishchess.org) (GPL-3.0)
- [Lucide](https://lucide.dev) icons ([ISC and MIT](data/lucide/LICENSE))
- Literata, Commissioner and JetBrains Mono fonts ([OFL 1.1](data/fonts/LICENSE.txt))

Zatrikion is not affiliated with Lichess or Chess.com. A side project.

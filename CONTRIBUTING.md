# Contributing to Zatrikion

Bug reports, ideas, translations and pull requests are welcome.

## Reporting a bug

[Open an issue](https://github.com/giannistolou/zatrikion/issues) with your distribution, how you installed Zatrikion, what you did and what happened. Never paste your Lichess token.

## Changing the code

1. For anything large, open an issue first so we can agree on it.
2. Set up and test as described under [Development](README.md#development).
3. Keep `zatrikion/core` free of GTK.
4. If you changed any text, follow [Translations](README.md#translations).
5. Run `make check` before opening a pull request.

AI-assisted changes are fine. Say so in the pull request, and check the result yourself.

Zatrikion must never help anyone cheat: no engine help during an ongoing game.

Contributions are licensed under [GPL-3.0-or-later](LICENSE).

#!/bin/sh
# Start Zatrikion. The first run creates .venv and installs python-chess.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
if [ ! -x .venv/bin/python ]; then
    python3 -m venv --system-site-packages .venv && .venv/bin/pip install -q chess || { rm -rf .venv; exit 1; }
fi
# Compile the translations when they are new or changed (needs gettext).
if command -v msgfmt >/dev/null; then
    for po in po/*.po; do
        mo=zatrikion/locale/$(basename "$po" .po)/LC_MESSAGES/zatrikion.mo
        if [ ! -f "$mo" ] || [ "$po" -nt "$mo" ]; then
            mkdir -p "$(dirname "$mo")" && msgfmt -o "$mo" "$po"
        fi
    done
fi
exec .venv/bin/python -m zatrikion "$@"

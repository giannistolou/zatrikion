#!/bin/sh
# Add Zatrikion to the app grid for this user (needed for notifications).
here=$(dirname "$(readlink -f "$0")")
share=${XDG_DATA_HOME:-$HOME/.local/share}
mkdir -p "$share/applications" "$share/icons/hicolor/scalable/apps" || exit 1
cp "$here/data/icons/hicolor/scalable/apps/gr.brownbear.Zatrikion.svg" \
   "$share/icons/hicolor/scalable/apps/" || exit 1
cat > "$share/applications/gr.brownbear.Zatrikion.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Zatrikion
Comment=Play on Lichess and review your games with Stockfish
Exec="$here/run.sh"
Icon=gr.brownbear.Zatrikion
Categories=Game;BoardGame;
Terminal=false
StartupNotify=true
EOF
echo "Installed. Zatrikion is now in your app grid."

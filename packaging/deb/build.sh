#!/bin/sh
# Build dist/zatrikion_<version>_all.deb. Needs dpkg-dev, make, gettext, curl, python3.
set -eu
cd "$(dirname "$0")/../.."
version=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' zatrikion/__init__.py)
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
chmod 755 "$root"

make install PREFIX=/usr DESTDIR="$root"
# Bundled, the same python-chess version as the other packages
sh packaging/fetch-chess.sh "$root.whl"
python3 -m zipfile -e "$root.whl" "$root/usr/share/zatrikion"
rm "$root.whl"
install -Dm644 LICENSE "$root/usr/share/doc/zatrikion/copyright"

mkdir "$root/DEBIAN"
cat > "$root/DEBIAN/control" <<EOF
Package: zatrikion
Version: $version
Architecture: all
Maintainer: Zatrikion <https://github.com/giannistolou/zatrikion/issues>
Section: games
Priority: optional
Homepage: https://github.com/giannistolou/zatrikion
Depends: python3 (>= 3.11), python3-gi, python3-gi-cairo, python3-cairo,
 gir1.2-gtk-4.0, gir1.2-adw-1 (>= 1.8), gir1.2-rsvg-2.0, gir1.2-secret-1,
 libgtk-4-media-gstreamer, gstreamer1.0-plugins-good,
 stockfish
Description: Play on Lichess and review your games with Stockfish
 A GNOME chess app: play on Lichess, solve puzzles, and review your games with
 Stockfish on your own computer. Not affiliated with Lichess or Chess.com.
EOF

mkdir -p dist
dpkg-deb --root-owner-group --build "$root" "dist/zatrikion_${version}_all.deb"

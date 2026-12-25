#!/bin/sh
# Build dist/Zatrikion-<version>-x86_64.AppImage.
# GTK, libadwaita and Python come from conda-forge, whose builds can be moved;
# Stockfish is compiled from its release tag and linked statically.
# Needs curl, git, make, g++, gettext and file.
set -eu
cd "$(dirname "$0")/../.."
src=$PWD
version=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' zatrikion/__init__.py)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
app=$work/Zatrikion.AppDir

fetch() {  # url file sha256
    curl -fsSL -o "$work/$2" "$1"
    echo "$3  $work/$2" | sha256sum -c >/dev/null
    chmod +x "$work/$2"
}
fetch https://github.com/mamba-org/micromamba-releases/releases/download/2.10.0-1/micromamba-linux-64 \
    micromamba 73ffc9f5294c552c6abf3c647a014e3076a19e6dccd01286302e923a1cba9d1d
fetch https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage \
    appimagetool ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0
fetch https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64 \
    runtime 2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d

MAMBA_ROOT_PREFIX=$work/mamba "$work/micromamba" create -y -q -p "$app/usr" -c conda-forge \
    --override-channels python=3.13 pygobject=3.58 pycairo gtk4 libadwaita=1.8 \
    librsvg libsecret adwaita-icon-theme hicolor-icon-theme gsettings-desktop-schemas \
    fontconfig ca-certificates

git clone -q --depth 1 --branch sf_19 https://github.com/official-stockfish/Stockfish.git "$work/stockfish"
test "$(git -C "$work/stockfish" rev-parse HEAD)" = edb0d9db6731067ec50ce619ff372b463bc4dd5d
make -C "$work/stockfish/src" -j"$(nproc)" build ARCH=x86-64-sse41-popcnt EXTRALDFLAGS=-static >/dev/null
install -Dm755 "$work/stockfish/src/stockfish" "$app/usr/bin/stockfish"
install -Dm644 "$work/stockfish/Copying.txt" "$app/usr/share/licenses/stockfish/Copying.txt"

make -C "$src" install PREFIX="$app/usr" >/dev/null
sh packaging/fetch-chess.sh "$work/chess.whl"
"$app/usr/bin/python3" -m zipfile -e "$work/chess.whl" "$app/usr/share/zatrikion"
install -Dm644 LICENSE "$app/usr/share/licenses/zatrikion/LICENSE"

# Graphics libraries must match the computer's drivers, so use the computer's
rm -f "$app"/usr/lib/libEGL.so* "$app"/usr/lib/libGL.so* "$app"/usr/lib/libGLX.so* \
    "$app"/usr/lib/libGLdispatch.so*

# Leave out what only building needs
rm -rf "$app/usr/include" "$app/usr/conda-meta" "$app/usr/share/man" "$app/usr/share/doc" \
    "$app/usr/share/gtk-doc" "$app/usr/share/gir-1.0" "$app/usr/lib/pkgconfig" \
    "$app/usr/lib/python3.13/test"
rm -rf "$app/usr/share/terminfo" "$app/usr/x86_64-conda-linux-gnu"
find "$app/usr/bin" -mindepth 1 ! -name 'python3*' ! -name stockfish \
    ! -name glib-compile-schemas ! -name gdk-pixbuf-query-loaders -delete
find "$app/usr" \( -name '*.a' -o -name '__pycache__' \) -prune -exec rm -rf {} +

"$app/usr/bin/glib-compile-schemas" "$app/usr/share/glib-2.0/schemas"
mkdir -p "$app/usr/lib/gio/modules"
loaders=$(echo "$app"/usr/lib/gdk-pixbuf-2.0/*/loaders)
GDK_PIXBUF_MODULEDIR=$loaders "$app/usr/bin/gdk-pixbuf-query-loaders" |
    sed "s|$app|@APPDIR@|g" > "$app/usr/lib/loaders.cache.in"

install -m755 packaging/appimage/AppRun "$app/AppRun"
sed 's/^Exec=.*/Exec=AppRun/' data/gr.brownbear.Zatrikion.desktop > "$app/gr.brownbear.Zatrikion.desktop"
cp data/icons/hicolor/scalable/apps/gr.brownbear.Zatrikion.svg "$app/"

mkdir -p dist
ARCH=x86_64 "$work/appimagetool" --appimage-extract-and-run --no-appstream \
    --runtime-file "$work/runtime" "$app" "dist/Zatrikion-$version-x86_64.AppImage"

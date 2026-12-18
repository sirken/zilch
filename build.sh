#!/usr/bin/env bash
# Build Zilch with PyInstaller and package it as AppImages.
#
# Usage: ./build.sh [qt|wx|all]
#   qt    Qt6 (PySide6) build -> dist/Zilch-<ver>-x86_64.AppImage
#   wx    wxPython build      -> dist/Zilch-wx-<ver>-x86_64.AppImage
#   all   both (default)
#
# appimagetool and the AppImage runtime are downloaded into ./tools/ on first use.
set -euo pipefail
cd "$(dirname "$0")"

target="${1:-all}"
version="$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml | head -1)"
arch="x86_64"
tools_dir="tools"
appimagetool="$tools_dir/appimagetool-$arch.AppImage"
runtime="$tools_dir/runtime-$arch"

ensure_appimagetool() {
    if [[ ! -x "$appimagetool" ]]; then
        echo "==> Downloading appimagetool..."
        mkdir -p "$tools_dir"
        curl -fL -o "$appimagetool" \
            "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$arch.AppImage"
        chmod +x "$appimagetool"
    fi
}

# appimagetool otherwise downloads the AppImage runtime on every build;
# keep a copy in tools/ so builds work offline.
ensure_runtime() {
    if [[ ! -s "$runtime" ]]; then
        echo "==> Downloading AppImage runtime..."
        mkdir -p "$tools_dir"
        curl -fL -o "$runtime" \
            "https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-$arch"
    fi
}

# make_appimage <pyinstaller dist dir> <exe name> <desktop file> <output name>
make_appimage() {
    local bundle="$1" exe="$2" desktop="$3" out="$4"
    local appdir="build/AppDir-$exe"
    rm -rf "$appdir"
    mkdir -p "$appdir/usr/lib" "$appdir/usr/share/icons/hicolor/256x256/apps" \
             "$appdir/usr/share/applications"
    cp -a "dist/$bundle" "$appdir/usr/lib/zilch"
    cp "packaging/$desktop" "$appdir/$desktop"
    cp "packaging/$desktop" "$appdir/usr/share/applications/$desktop"
    cp src/zilch/resources/icon.png "$appdir/zilch.png"
    cp src/zilch/resources/icon.png "$appdir/usr/share/icons/hicolor/256x256/apps/zilch.png"
    ln -s zilch.png "$appdir/.DirIcon"
    cat > "$appdir/AppRun" <<APPRUN
#!/bin/sh
HERE="\$(dirname "\$(readlink -f "\$0")")"
exec "\$HERE/usr/lib/zilch/$exe" "\$@"
APPRUN
    chmod +x "$appdir/AppRun"
    ensure_appimagetool
    ensure_runtime
    echo "==> Packaging dist/$out"
    ARCH="$arch" "$appimagetool" --appimage-extract-and-run --no-appstream \
        --runtime-file "$runtime" "$appdir" "dist/$out"
}

build_qt() {
    echo "==> Building Qt (PySide6) bundle..."
    uv run --extra qt pyinstaller zilch-qt.spec --clean --noconfirm
    make_appimage zilch-qt zilch zilch.desktop "Zilch-$version-$arch.AppImage"
}

build_wx() {
    echo "==> Building wxPython bundle..."
    uv run --extra wx pyinstaller zilch-wx.spec --clean --noconfirm
    make_appimage zilch-wx zilch-wx zilch-wx.desktop "Zilch-wx-$version-$arch.AppImage"
}

case "$target" in
    qt)  build_qt ;;
    wx)  build_wx ;;
    all) build_qt; build_wx ;;
    *)   echo "Usage: $0 [qt|wx|all]" >&2; exit 1 ;;
esac

echo "==> Done:"
ls -lh dist/*.AppImage

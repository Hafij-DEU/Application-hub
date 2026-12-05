#!/bin/sh
# Build dist/App_Hub-<version>-x86_64.AppImage (needs appimagetool: in PATH or $APPIMAGETOOL).
# --appdir-only stops after building the AppDir (dist/AppDir), e.g. to test it.
set -eu
cd "$(dirname "$0")"
. ./stage-files.sh
VERSION=$(app_hub_version)
BUILD=$(mktemp -d)
trap 'rm -rf "$BUILD"' EXIT
APPDIR=$BUILD/AppHub.AppDir
mkdir -p dist
stage_files "$APPDIR"
install -m755 appimage/AppRun "$APPDIR/AppRun"
cp data/io.github.hafij_bge.AppHub.desktop "$APPDIR/"
cp data/io.github.hafij_bge.AppHub.svg "$APPDIR/"
ln -s io.github.hafij_bge.AppHub.svg "$APPDIR/.DirIcon"
chmod -R u+rwX,go+rX,go-w "$APPDIR"
if [ "${1:-}" = "--appdir-only" ]; then
    rm -rf dist/AppDir && cp -a "$APPDIR" dist/AppDir
    echo "dist/AppDir"
    exit 0
fi
TOOL=${APPIMAGETOOL:-appimagetool}
ARCH=x86_64 VERSION="$VERSION" "$TOOL" --no-appstream "$APPDIR" "dist/App_Hub-${VERSION}-x86_64.AppImage"

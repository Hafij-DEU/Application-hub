#!/bin/sh
# Build dist/app-hub_<version>_all.deb
set -eu
cd "$(dirname "$0")"
. ./stage-files.sh
VERSION=$(app_hub_version)
# Stage in /tmp: on NTFS/FAT drives every file is 777, which dpkg-deb rejects.
BUILD=$(mktemp -d)
trap 'rm -rf "$BUILD"' EXIT
ROOT=$BUILD/root
mkdir -p "$ROOT/DEBIAN" dist
chmod 755 "$ROOT" "$ROOT/DEBIAN"

stage_files "$ROOT"

SIZE=$(du -sk --exclude=DEBIAN "$ROOT" | cut -f1)
sed -e "s/@VERSION@/$VERSION/" -e "s/@SIZE@/$SIZE/" debian/control > "$ROOT/DEBIAN/control"
echo /etc/xdg/autostart/app-hub-login-check.desktop > "$ROOT/DEBIAN/conffiles"
install -m755 debian/postrm "$ROOT/DEBIAN/postrm"

dpkg-deb --root-owner-group -Zxz --build "$ROOT" "dist/app-hub_${VERSION}_all.deb"

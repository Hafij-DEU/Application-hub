#!/bin/sh
# stage_files ROOT: install App Hub's files under ROOT (/usr layout).
# Shared by build-deb.sh, build-rpm.sh and build-appimage.sh.
stage_files() {
    ROOT=$1
    install -Dm755 data/app-hub "$ROOT/usr/bin/app-hub"
    install -Dm755 src/app-hub-helper "$ROOT/usr/lib/app-hub/app-hub-helper"
    install -Dm644 src/catalog.json "$ROOT/usr/lib/app-hub/catalog.json"
    install -Dm644 src/changelog.json "$ROOT/usr/lib/app-hub/changelog.json"
    install -Dm644 src/library-default.json "$ROOT/usr/lib/app-hub/library-default.json"
    for f in src/app_hub/*.py; do install -Dm644 "$f" "$ROOT/usr/lib/app-hub/app_hub/$(basename "$f")"; done
    for f in src/icons/*.png; do install -Dm644 "$f" "$ROOT/usr/lib/app-hub/icons/$(basename "$f")"; done
    install -Dm644 data/io.github.hafij_bge.AppHub.desktop "$ROOT/usr/share/applications/io.github.hafij_bge.AppHub.desktop"
    install -Dm644 data/io.github.hafij_bge.AppHub.svg "$ROOT/usr/share/icons/hicolor/scalable/apps/io.github.hafij_bge.AppHub.svg"
    # The SVG holds the picture as pixels, so the small sizes ship ready-made.
    for s in 16x16 22x22 24x24 32x32; do
        install -Dm644 "data/icons/$s.png" "$ROOT/usr/share/icons/hicolor/$s/apps/io.github.hafij_bge.AppHub.png"
    done
    install -Dm644 data/io.github.hafij_bge.AppHub.policy "$ROOT/usr/share/polkit-1/actions/io.github.hafij_bge.AppHub.policy"
    install -Dm644 data/io.github.hafij_bge.AppHub.service "$ROOT/usr/share/dbus-1/services/io.github.hafij_bge.AppHub.service"
    install -Dm644 data/app-hub-login-check.desktop "$ROOT/etc/xdg/autostart/app-hub-login-check.desktop"
    install -Dm644 README.md "$ROOT/usr/share/doc/app-hub/README.md"
    install -Dm644 LICENSE "$ROOT/usr/share/doc/app-hub/copyright"
    install -Dm644 THIRD_PARTY_NOTICES.md "$ROOT/usr/share/doc/app-hub/THIRD_PARTY_NOTICES.md"
}

app_hub_version() {
    python3 -B -c 'import sys; sys.path.insert(0, "src"); import app_hub; print(app_hub.__version__)'
}

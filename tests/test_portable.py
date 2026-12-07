"""AppImage and Flatpak file installs (app_hub.portable)."""

import os
import shutil
import struct
import subprocess
import zlib

import pytest

from app_hub import portable


def test_kind_of():
    assert portable.kind_of("Tool-1.0-x86_64.AppImage") == "appimage"
    assert portable.kind_of("tool.appimage") == "appimage"
    assert portable.kind_of("org.app.flatpak") == "flatpak"
    assert portable.kind_of("org.app.FlatpakRef") == "flatpakref"
    assert portable.kind_of("tool.deb") == ""


def test_version_from_name():
    assert portable.version_from_name("Tool-1.2.3-x86_64.AppImage") == "1.2.3"
    assert portable.version_from_name("tool_v2.0.AppImage") == "2.0"
    assert portable.version_from_name("Tool.AppImage") == ""


def test_bundle_app_id(tmp_path):
    p = tmp_path / "x.flatpak"
    p.write_bytes(b"\x00junk[Application]\nname=org.example.Demo\nruntime=org.freedesktop.Platform\x00")
    assert portable.bundle_app_id(str(p)) == "org.example.Demo"
    p.write_bytes(b"\x00\x01app/org.example.Other/x86_64/stable\x00")
    assert portable.bundle_app_id(str(p)) == "org.example.Other"
    p.write_bytes(b"nothing here")
    assert portable.bundle_app_id(str(p)) == ""


def test_flatpakref_info(tmp_path):
    p = tmp_path / "a.flatpakref"
    p.write_text("[Flatpak Ref]\nName=org.example.Ref\nTitle=Ref App\nUrl=https://dl.flathub.org/repo/\n")
    info = portable.flatpakref_info(str(p))
    assert info["Name"] == "org.example.Ref" and info["Title"] == "Ref App"


def _png():
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b""))


@pytest.mark.skipif(not (shutil.which("mksquashfs") and shutil.which("unsquashfs")),
                    reason="needs squashfs-tools")
def test_appimage_install(tmp_path, monkeypatch):
    root = tmp_path / "root"
    root.mkdir()
    (root / "demo.desktop").write_text("[Desktop Entry]\nType=Application\nName=Demo Tool\nComment=Demo\n"
                                       "Icon=demo\nExec=demo\nX-AppImage-Version=4.5\n")
    (root / "demo.png").write_bytes(_png())
    os.symlink("demo.png", root / ".DirIcon")
    subprocess.run(["mksquashfs", str(root), str(tmp_path / "fs"), "-quiet", "-noappend", "-all-root",
                    "-no-progress"], check=True, capture_output=True)
    image = tmp_path / "Demo-1.0-x86_64.AppImage"
    image.write_bytes(open("/usr/bin/true", "rb").read() + (tmp_path / "fs").read_bytes())

    info = portable.appimage_info(str(image))
    try:
        assert info["name"] == "Demo Tool" and info["version"] == "4.5"
        assert info["icon"].endswith("demo.png")
    finally:
        shutil.rmtree(info["tmp"], ignore_errors=True)

    home = tmp_path / "home"
    monkeypatch.setattr(portable, "APPIMAGE_HOME", str(home / "Applications"))
    monkeypatch.setattr(portable, "DESKTOP_DIR", str(home / "applications"))
    monkeypatch.setattr(portable, "ICON_DIR", str(home / "icons"))
    dest, desktop, icon = portable.install_appimage(str(image), log=lambda *_: None)
    assert dest.endswith("Applications/Demo-Tool.AppImage") and os.access(dest, os.X_OK)
    assert image.exists()                       # copied, not moved
    text = open(desktop).read()
    assert "Name=Demo Tool" in text and f"Icon={icon}" in text and "X-AppImage-Version=4.5" in text
    assert os.path.isfile(icon)


def _electron_image(tmp_path):
    root = tmp_path / "eroot"
    root.mkdir()
    (root / "el.desktop").write_text("[Desktop Entry]\nType=Application\nName=El App\nExec=el\n")
    (root / "chrome-sandbox").write_bytes(b"x")
    subprocess.run(["mksquashfs", str(root), str(tmp_path / "efs"), "-quiet", "-noappend", "-all-root",
                    "-no-progress"], check=True, capture_output=True)
    image = tmp_path / "El-2.0-x86_64.AppImage"
    image.write_bytes(open("/usr/bin/true", "rb").read() + (tmp_path / "efs").read_bytes())
    return image


@pytest.mark.parametrize("blocked", [True, False])
def test_electron_appimage_no_sandbox(tmp_path, monkeypatch, blocked):
    image = _electron_image(tmp_path)
    home = tmp_path / "home"
    monkeypatch.setattr(portable, "APPIMAGE_HOME", str(home / "Applications"))
    monkeypatch.setattr(portable, "DESKTOP_DIR", str(home / "applications"))
    monkeypatch.setattr(portable, "ICON_DIR", str(home / "icons"))
    monkeypatch.setattr(portable, "userns_blocked", lambda: blocked)
    dest, desktop, _icon = portable.install_appimage(str(image), log=lambda *_: None)
    exec_line = [l for l in open(desktop).read().splitlines() if l.startswith("Exec=")][0]
    assert exec_line == f'Exec="{dest}"' + (" --no-sandbox" if blocked else "") + " %U"

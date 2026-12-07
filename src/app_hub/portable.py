"""AppImage and Flatpak bundle installs (no root needed).

Used by "Install a File…" (beside .deb files) and `app-hub install-file`.

AppImages go to ~/Applications with a launcher in ~/.local/share/applications;
the name, summary and icon come from the AppImage itself (read from its squashfs
with unsquashfs, never by running it). Flatpaks go into the user's own Flatpak
installation, so neither needs a password.
"""

import os
import re
import shutil
import stat
import struct
import subprocess
import tempfile

from . import core, inventory

APPIMAGE_HOME = os.path.join(inventory.HOME, "Applications")
DESKTOP_DIR = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(inventory.HOME, ".local/share"),
                           "applications")
FLATPAK_USER = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(inventory.HOME, ".local/share"),
                            "flatpak")
ICON_DIR = os.path.join(inventory.DATA_DIR, "appimage-icons")
FLATHUB_REPO = "https://dl.flathub.org/repo/flathub.flatpakrepo"

KINDS = {"appimage": "AppImage", "flatpak": "Flatpak"}


def kind_of(name):
    """"appimage", "flatpak", "flatpakref" or "" for a file name."""
    low = name.lower()
    if low.endswith(".appimage"):
        return "appimage"
    if low.endswith(".flatpak"):
        return "flatpak"
    if low.endswith(".flatpakref"):
        return "flatpakref"
    return ""


def slug(text, fallback="app"):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text or "").strip("-.") or fallback


def version_from_name(filename):
    """"1.2.3" from names like Tool-1.2.3-x86_64.AppImage, or ""."""
    m = re.search(r"[-_ ]v?(\d+(?:\.\d+)+)", filename)
    return m.group(1) if m else ""


# --- AppImage ------------------------------------------------------------------

def _squashfs_offset(path):
    """Where the squashfs image of a type 2 AppImage starts (the end of its ELF runtime)."""
    with open(path, "rb") as f:
        head = f.read(64)
    if len(head) < 52 or head[:4] != b"\x7fELF":
        raise core.HubError("not an AppImage (not an ELF executable)")
    endian = "<" if head[5] == 1 else ">"
    if head[4] == 2:            # 64-bit
        shoff, = struct.unpack_from(endian + "Q", head, 0x28)
        shentsize, shnum = struct.unpack_from(endian + "HH", head, 0x3A)
    else:
        shoff, = struct.unpack_from(endian + "I", head, 0x20)
        shentsize, shnum = struct.unpack_from(endian + "HH", head, 0x2E)
    return shoff + shentsize * shnum


def _unsquash(path, offset, dest, names):
    return subprocess.run(["unsquashfs", "-q", "-n", "-f", "-o", str(offset), "-d", dest, path, *names],
                          capture_output=True, text=True, timeout=60)


def appimage_info(path):
    """{name, summary, categories, wmclass, version, icon (temp file or ""), tmp} read from inside an
    AppImage without running it. Missing pieces are empty; the caller removes info["tmp"]."""
    info = {"name": "", "summary": "", "categories": "", "wmclass": "", "version": "", "icon": "", "tmp": "",
            "electron": False}
    if not shutil.which("unsquashfs"):
        return info
    try:
        offset = _squashfs_offset(path)
        listing = subprocess.run(["unsquashfs", "-o", str(offset), "-l", "-d", "", path],
                                 capture_output=True, text=True, timeout=60).stdout.splitlines()
    except (core.HubError, OSError, subprocess.SubprocessError, struct.error):
        return info
    top = [line.strip().lstrip("/") for line in listing if line.strip() and "/" not in line.strip().lstrip("/")]
    desktops = [n for n in top if n.endswith(".desktop")]
    info["electron"] = "chrome-sandbox" in top
    icons = [n for n in top if n == ".DirIcon" or n.lower().endswith((".png", ".svg"))]
    tmp = tempfile.mkdtemp(prefix="app-hub-appimage-")
    info["tmp"] = tmp
    try:
        _unsquash(path, offset, tmp, desktops[:1] + icons)
    except (OSError, subprocess.SubprocessError):
        return info
    if desktops:
        from gi.repository import GLib
        kf = GLib.KeyFile()
        try:
            kf.load_from_file(os.path.join(tmp, desktops[0]), GLib.KeyFileFlags.NONE)
            for key, field in (("Name", "name"), ("Comment", "summary"), ("Categories", "categories"),
                               ("StartupWMClass", "wmclass"), ("X-AppImage-Version", "version")):
                try:
                    info[field] = kf.get_locale_string("Desktop Entry", key, None) if key in ("Name", "Comment") \
                        else kf.get_string("Desktop Entry", key)
                except GLib.Error:
                    pass
            icon_name = kf.get_string("Desktop Entry", "Icon")
        except GLib.Error:
            icon_name = ""
        icons = [n for n in icons if os.path.splitext(n)[0] == icon_name] + icons
    for name in icons:
        cand = os.path.join(tmp, name)
        for _ in range(4):      # .DirIcon is often a symlink to the real icon
            if not os.path.islink(cand):
                break
            target = os.readlink(cand).lstrip("/")
            if ".." in target.split("/"):
                break
            try:
                _unsquash(path, offset, tmp, [target])
            except (OSError, subprocess.SubprocessError):
                break
            cand = os.path.join(tmp, target)
        real = os.path.realpath(cand)
        if os.path.isfile(real) and real.startswith(tmp + os.sep) and os.path.getsize(real) < 4 * 1024 * 1024:
            with open(real, "rb") as f:
                head = f.read(256)
            if head.startswith(b"\x89PNG"):
                info["icon"], info["icon_ext"] = real, ".png"
                break
            if b"<svg" in head or head.lstrip().startswith(b"<?xml"):
                info["icon"], info["icon_ext"] = real, ".svg"
                break
    return info


def userns_blocked():
    """True when unprivileged user namespaces are off for normal apps (Ubuntu 24.04+ AppArmor default)."""
    for key, blocked in (("/proc/sys/kernel/apparmor_restrict_unprivileged_userns", "1"),
                         ("/proc/sys/kernel/unprivileged_userns_clone", "0")):
        try:
            with open(key) as f:
                if f.read().strip() == blocked:
                    return True
        except OSError:
            pass
    return False


def install_appimage(src, name="", summary="", log=print, move=False):
    """Put an AppImage in ~/Applications with a launcher (same name again = replaced).
    Returns (path, desktop file, icon)."""
    from .favorites import desktop_exec_arg, desktop_string
    info = appimage_info(src)
    try:
        name = name or info["name"] or re.split(r"[-_ ]v?\d", os.path.basename(src)[:-9])[0] or "AppImage"
        base = slug(name)
        os.makedirs(APPIMAGE_HOME, exist_ok=True)
        dest = os.path.join(APPIMAGE_HOME, f"{base}.AppImage")
        if os.path.realpath(src) != os.path.realpath(dest):
            tmp = dest + ".part"
            if move:
                shutil.move(src, tmp)
            else:
                shutil.copyfile(src, tmp)
            os.replace(tmp, dest)
        os.chmod(dest, os.stat(dest).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        log(f"saved {dest}")
        icon_value = "application-x-executable"
        if info["icon"]:
            os.makedirs(ICON_DIR, exist_ok=True)
            for old in (os.path.join(ICON_DIR, base + e) for e in (".png", ".svg")):
                core._unlink(old)
            icon_path = os.path.join(ICON_DIR, base + info["icon_ext"])
            shutil.copyfile(info["icon"], icon_path)
            icon_value = icon_path
    finally:
        if info["tmp"]:
            shutil.rmtree(info["tmp"], ignore_errors=True)
    desktop = os.path.join(DESKTOP_DIR, f"appimage-{base.lower()}.desktop")
    os.makedirs(DESKTOP_DIR, exist_ok=True)
    # An Electron AppImage needs either a root-owned setuid chrome-sandbox (impossible inside the
    # FUSE mount) or user namespaces. With namespaces blocked it aborts at once ("The SUID sandbox
    # helper binary was found, but is not configured correctly"), so start it without the sandbox.
    args = " --no-sandbox" if info["electron"] and userns_blocked() else ""
    if args:
        log("Electron app and user namespaces are blocked: launcher starts it with --no-sandbox")
    entry = ("[Desktop Entry]\nType=Application\n"
             f"Name={desktop_string(name)}\nComment={desktop_string(summary or info['summary'])}\n"
             f"Exec={desktop_exec_arg(dest)}{args} %U\nIcon={desktop_string(icon_value)}\nTerminal=false\n"
             f"Categories={desktop_string(info['categories']) or 'Utility;'}\n")
    version = info["version"] or version_from_name(os.path.basename(src))
    if version:
        entry += f"X-AppImage-Version={desktop_string(version)}\n"
    if info["wmclass"]:
        entry += f"StartupWMClass={desktop_string(info['wmclass'])}\n"
    with open(desktop + ".tmp", "w", encoding="utf-8") as f:
        f.write(entry)
    os.replace(desktop + ".tmp", desktop)
    subprocess.run(["update-desktop-database", "-q", DESKTOP_DIR], capture_output=True)
    log(f"added launcher {desktop}")
    return dest, desktop, icon_value


# --- Flatpak -------------------------------------------------------------------

def flatpak_installed(app_id):
    return bool(app_id) and os.path.isdir(os.path.join(FLATPAK_USER, "app", app_id))


def bundle_app_id(path):
    """The application id inside a .flatpak bundle (from its header), or ""."""
    try:
        with open(path, "rb") as f:
            head = f.read(2 * 1024 * 1024)
    except OSError:
        return ""
    m = re.search(rb"\[Application\]\s*\nname=([A-Za-z0-9_.-]+)", head)
    if not m:
        m = re.search(rb"app/([A-Za-z][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+){2,})/[a-z0-9_]+/[A-Za-z0-9_.-]+", head)
    return m.group(1).decode() if m else ""


def flatpakref_info(path):
    """{Name, Title, ...} of a .flatpakref file."""
    from gi.repository import GLib
    kf = GLib.KeyFile()
    try:
        kf.load_from_file(path, GLib.KeyFileFlags.NONE)
        return {k: kf.get_string("Flatpak Ref", k) for k in kf.get_keys("Flatpak Ref")[0]}
    except GLib.Error as e:
        raise core.HubError(f"not a .flatpakref file: {e.message}") from None


def _user_apps():
    r = inventory._run(["flatpak", "list", "--user", "--app", "--columns=application"], 60)
    return set(r.stdout.split())


def install_flatpak(path, log=print):
    """Install a .flatpak bundle or a .flatpakref into the user's installation. Returns the app id."""
    if not shutil.which("flatpak"):
        raise core.HubError("flatpak is not installed (sudo apt install flatpak)")
    ref = kind_of(path) == "flatpakref"
    app_id = flatpakref_info(path).get("Name", "") if ref else bundle_app_id(path)
    if not ref:
        # A bundle brings only the app; its runtime comes from Flathub.
        core.run_command(["flatpak", "remote-add", "--user", "--if-not-exists", "flathub", FLATHUB_REPO], log)
    before = _user_apps()
    rc, out = core.run_command(["flatpak", "install", "--user", "-y", "--noninteractive",
                                "--from" if ref else "--bundle", path], log)
    if rc != 0:
        raise core.HubError(f"flatpak install failed: {out.strip()[-300:]}")
    if not app_id:
        app_id = next(iter(_user_apps() - before), "")
    return app_id

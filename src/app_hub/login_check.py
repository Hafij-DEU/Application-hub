"""The update check at login: one desktop notification when installed apps have updates.

Started by /etc/xdg/autostart (`app-hub login-check`). It never opens a window, installs
nothing and exits at once, so nothing stays in memory. A click on the notification opens
the Updates page: the desktop starts App Hub through its D-Bus service for that.
"""

import os
import sys
import time

from . import ai, core

APP_ID = "io.github.hafij_bge.AppHub"
AUTOSTART = "/etc/xdg/autostart/app-hub-login-check.desktop"   # not there with the AppImage
SETTING = "check_at_login"
TRIES = 4          # the network may come up after the login
PAUSE = 45         # seconds between tries
SHOWN = 5          # names in the notification


def enabled():
    return ai.load_settings().get(SETTING, True) is not False


def unanswered(apps):
    """Whether GitHub could not be asked about any app (no network yet)."""
    return bool(apps) and all(a.error or (a.release and a.release.stale) for a in apps)


def pending(sleep=time.sleep):
    """Installed apps of My Apps and the Library that have an update."""
    apps = core.load_catalog()
    core.refresh_installed(apps)
    apps = [a for a in apps if a.installed]   # only these cost a GitHub request
    for left in reversed(range(TRIES)):
        core.check_all(apps)
        if not unanswered(apps) or not left:
            break
        sleep(PAUSE)
    return [a for a in apps if a.update_available]


def message(apps):
    names = list(dict.fromkeys(a.name for a in apps))
    title = "1 app update" if len(names) == 1 else f"{len(names)} app updates"
    more = len(names) - SHOWN
    return title, ", ".join(names[:SHOWN]) + (f" and {more} more" if more > 0 else "")


def notify(title, body, kind="updates", page="updates"):
    """Through the desktop's GTK notifications (GNOME), where the click works after this
    process has ended; other desktops get a plain notification."""
    from gi.repository import Gio, GLib
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    except GLib.Error:
        return False
    try:
        bus.call_sync(
            "org.gtk.Notifications", "/org/gtk/Notifications", "org.gtk.Notifications", "AddNotification",
            GLib.Variant("(ssa{sv})", (APP_ID, kind, {
                "title": GLib.Variant("s", title),
                "body": GLib.Variant("s", body),
                "default-action": GLib.Variant("s", "app.show-page"),
                "default-action-target": GLib.Variant("s", page),
            })), None, Gio.DBusCallFlags.NONE, 5000, None)
        return True
    except GLib.Error:
        pass
    try:
        bus.call_sync(
            "org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications",
            "Notify", GLib.Variant("(susssasa{sv}i)", (
                "Reefora Hub", 0, APP_ID, title, body + ("\nOpen Reefora Hub to update." if page == "updates" else ""), [],
                {"desktop-entry": GLib.Variant("s", APP_ID)}, -1)),
            None, Gio.DBusCallFlags.NONE, 5000, None)
        return True
    except GLib.Error:
        return False


def run():
    if not enabled() or os.geteuid() == 0:
        return 0
    apps = pending()
    if not apps:
        return 0
    if notify(*message(apps)):
        return 0
    print("app-hub: the desktop did not take the notification", file=sys.stderr)
    return 1

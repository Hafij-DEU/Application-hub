"""GTK 4 / libadwaita window: My Apps, Updates, Library, All Apps, AI Install and Cleaner tabs."""

import os
import re
import shutil
import subprocess
import sys
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

from . import APP_ID, __version__, ai, cleaner, core, favorites, history, inventory, library, updates  # noqa: E402
from . import device_count, login_check, owner, planner_glass, portable, update_offer, whats_new  # noqa: E402
from .look_options import LookOptions  # noqa: E402

# When this device was counted last, and whether it may be counted.
COUNT_FILE = os.path.join(os.path.dirname(core.SETTINGS), "device-count.json")

ICON_DIR = os.path.join(core.LIB_DIR, "icons")
CSS = """
/* Theme colors only, so Reefora Hub follows the system accent and light/dark style. */
.badge { font-size: 0.75em; font-weight: bold; padding: 2px 8px; border-radius: 999px;
         background: alpha(@accent_color, 0.15); color: @accent_color; }
.log-view { font-family: monospace; font-size: 0.9em; }
.disk-bar { padding: 6px 12px; }
.disk-level trough { min-height: 8px; }
.disk-level.warning progress { background-color: @warning_color; }
.disk-level.error progress { background-color: @error_color; }
.release-notes { font-size: 0.92em; }
.job-bar { padding: 8px 14px; background: alpha(@accent_color, 0.10); }
.job-bar .job-title { font-weight: 700; }

/* Cards and chips */
.section-title { font-weight: 800; font-size: 1.3em; }
.app-card { padding: 14px; border-radius: 16px; }
.app-card-wide { padding: 12px 14px; }
.app-card .app-name { font-weight: 700; font-size: 1.08em; margin-top: 4px; }
.app-card .app-summary { font-size: 0.9em; min-height: 2.6em; }
.app-card-icon { -gtk-icon-shadow: 0 2px 6px alpha(black, 0.18); }
.chip { font-size: 0.8em; font-weight: 600; padding: 3px 10px; border-radius: 999px;
        background: alpha(currentColor, 0.08); }
.new-tag { font-size: 0.75em; font-weight: 800; padding: 3px 8px; border-radius: 999px;
           background: #d32f2f; color: white; }
.chip.ok { background: alpha(@success_color, 0.15); color: @success_color; }
.chip.update { background: alpha(@accent_color, 0.18); color: @accent_color; }
.chip.error { background: alpha(@error_color, 0.15); color: @error_color; }
"""


def _idle(fn, *args):
    GLib.idle_add(lambda: fn(*args) and False)


def _thread(fn, *args):
    threading.Thread(target=fn, args=args, daemon=True).start()


_release_pending = False


def release_memory_soon():
    """core.release_memory() a few seconds from now, once GTK has dropped replaced widgets;
    several calls in a row share one run."""
    global _release_pending
    if _release_pending:
        return

    def run():
        global _release_pending
        _release_pending = False
        core.release_memory()
        return False
    _release_pending = True
    GLib.timeout_add_seconds(3, run)


def make_icon(icon, size=40, fallback="application-x-executable"):
    img = Gtk.Image(pixel_size=size)
    gicon = None
    if icon:
        try:
            gicon = Gio.Icon.new_for_string(icon)
        except GLib.Error:
            gicon = None
    if isinstance(gicon, Gio.ThemedIcon):
        theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        if not theme.has_gicon(gicon):
            gicon = None
    if isinstance(gicon, Gio.FileIcon) and not os.path.exists(gicon.get_file().get_path() or ""):
        gicon = None
    if gicon:
        img.set_from_gicon(gicon)
    else:
        img.set_from_icon_name(fallback)
    return img


def icon_file(icon):
    """Resolve an icon string to a file (to keep it after the app is gone)."""
    if not icon:
        return ""
    if os.path.isabs(icon):
        return icon if os.path.exists(icon) else ""
    try:
        theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        paintable = theme.lookup_by_gicon(Gio.Icon.new_for_string(icon), 96, 1, Gtk.TextDirection.NONE, 0)
        f = paintable.get_file()
        return f.get_path() if f else ""
    except (GLib.Error, TypeError):
        return ""


def badge(channel, label):
    lbl = Gtk.Label(label=label, valign=Gtk.Align.CENTER)
    lbl.add_css_class("badge")
    lbl.add_css_class(f"ch-{channel}")
    return lbl


def flat_button(icon, tooltip, cb):
    btn = Gtk.Button(icon_name=icon, tooltip_text=tooltip, valign=Gtk.Align.CENTER)
    btn.add_css_class("flat")
    btn.connect("clicked", lambda *_: cb())
    return btn


def text_button(label, cb, style=None):
    btn = Gtk.Button(label=label, valign=Gtk.Align.CENTER)
    if style:
        btn.add_css_class(style)
    btn.connect("clicked", lambda *_: cb())
    return btn


def scrolled_page(*children):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24,
                  margin_top=24, margin_bottom=24, margin_start=12, margin_end=12)
    for c in children:
        box.append(c)
    clamp = Adw.Clamp(maximum_size=860, child=box)
    return Gtk.ScrolledWindow(child=clamp, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER), box


def launch_desktop(path, fallback_app=None):
    info = None
    try:
        info = Gio.DesktopAppInfo.new_from_filename(path) if path else None
    except TypeError:
        info = None
    if info and shutil.which("gio"):
        env = dict(os.environ)
        try:
            token = Gdk.Display.get_default().get_app_launch_context().get_startup_notify_id(info, [])
        except (AttributeError, GLib.Error):
            token = None
        if token:
            env["XDG_ACTIVATION_TOKEN"] = env["DESKTOP_STARTUP_ID"] = token
        app_id = (info.get_id() or os.path.basename(path)).removesuffix(".desktop")
        try:
            proc = subprocess.Popen(core.in_own_scope(["gio", "launch", path], app_id), env=env,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL)
            GLib.child_watch_add(GLib.PRIORITY_DEFAULT, proc.pid, lambda *_: None)
            return True
        except OSError:
            pass
    if info:
        try:
            if info.launch([], None):
                return True
        except GLib.Error:
            pass
    if fallback_app:
        core.launch(fallback_app)
        return True
    return False


def set_hub_icon(img, app):
    """Icon of a GitHub-release app: its installed launcher, Library icon or bundled icon."""
    info = None
    if app.installed and app.desktop and not app.renamed:
        try:
            info = Gio.DesktopAppInfo.new(app.desktop)
        except TypeError:
            info = None
    bundled = os.path.join(ICON_DIR, f"{app.id}.png")
    if info and info.get_icon():
        img.set_from_gicon(info.get_icon())
    elif app.icon and os.path.exists(app.icon):
        img.set_from_gicon(Gio.FileIcon.new(Gio.File.new_for_path(app.icon)))
    elif os.path.exists(bundled):
        img.set_from_file(bundled)
    else:
        img.set_from_icon_name("application-x-executable")


def disk_usage(path):
    """(free, total) bytes of the filesystem holding path."""
    try:
        st = os.statvfs(path)
    except OSError:
        return 0, 0
    return st.f_bavail * st.f_frsize, st.f_blocks * st.f_frsize


# --------------------------------------------------------------------------
# My Apps: App Hub catalog + Favorites
# --------------------------------------------------------------------------

def section_header(title, description, suffix=None):
    """Bold section title with a dim description and optional widgets on the right."""
    box = Gtk.Box(spacing=12, margin_bottom=4)
    text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.END)
    title_lbl = Gtk.Label(label=title, xalign=0, css_classes=["section-title"])
    text.append(title_lbl)
    if description:
        text.append(Gtk.Label(label=description, xalign=0, wrap=True, css_classes=["dim-label", "caption"]))
    box.append(text)
    if suffix:
        suffix.set_valign(Gtk.Align.END)
        box.append(suffix)
    return box


def chip(text, kind=""):
    lbl = Gtk.Label(label=text, ellipsize=Pango.EllipsizeMode.END, max_width_chars=22,
                    css_classes=["chip"] + ([kind] if kind else []))
    return lbl


class HubCard(Gtk.FlowBoxChild):
    """One GitHub-release app as a card: icon, name, summary, status chip, main button and a ⋮ menu."""

    def __init__(self, section, app, wide=False):
        super().__init__(focusable=False)
        self.section, self.app, self.cancel = section, app, None
        win = section.win
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, css_classes=["card", "app-card"])
        self.set_child(card)

        top = Gtk.Box(spacing=12)
        self.icon = Gtk.Image(pixel_size=48 if wide else 52, halign=Gtk.Align.START,
                              hexpand=not wide, css_classes=["app-card-icon"])
        top.append(self.icon)
        self.menu_btn = Gtk.MenuButton(icon_name="view-more-symbolic", valign=Gtk.Align.START,
                                       tooltip_text="More", css_classes=["flat", "circular"])
        menu = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=4, margin_bottom=4)
        self.popover = Gtk.Popover(child=menu)
        self.menu_btn.set_popover(self.popover)

        def item(label, icon, cb, destructive=False):
            btn = Gtk.Button(css_classes=["flat"] + (["destructive-action"] if destructive else []))
            btn.set_child(Adw.ButtonContent(icon_name=icon, label=label, halign=Gtk.Align.START))
            btn.connect("clicked", lambda *_: (self.popover.popdown(), cb()))
            menu.append(btn)
            return btn
        item("Release page", "web-browser-symbolic", self.on_web)
        if app.browser_extensions:
            item("Get Browser Extension", "application-x-addon-symbolic", self.on_get_extension)
            item("Open Extension Folder", "folder-symbolic", self.on_open_extension)
            item("Save Extension .zip to Downloads", "folder-download-symbolic", self.on_save_extension_zip)
        self.remove_item = item("Uninstall", "user-trash-symbolic", lambda: section.uninstall(self.app), True)
        if section.removable or app.section == "mine":
            where = "My Apps" if app.section == "mine" else "Library"
            item(f"Remove from {where}", "list-remove-symbolic", lambda: section.remove_from_library(self.app))
        name = Gtk.Label(label=app.name, xalign=0, ellipsize=Pango.EllipsizeMode.END,
                         max_width_chars=20, css_classes=["app-name"])
        self.summary = Gtk.Label(label=app.summary or "", xalign=0, yalign=0, wrap=True, lines=2,
                                 width_chars=18, max_width_chars=26, ellipsize=Pango.EllipsizeMode.END,
                                 css_classes=["dim-label", "app-summary"])
        self.chip = chip("")
        self.chip.set_halign(Gtk.Align.START)
        self.chip.set_valign(Gtk.Align.CENTER)
        self.progress = Gtk.ProgressBar(visible=False, show_text=True, valign=Gtk.Align.CENTER)
        buttons = Gtk.Box(spacing=6, homogeneous=not wide, valign=Gtk.Align.CENTER)
        self.open_btn = text_button("Open", lambda: win.open_hub(self.app))
        self.main_btn = text_button("", self.on_main)
        self.ext_btn = text_button("Extension", self.on_get_extension)
        self.ext_btn.set_tooltip_text("Download the newest browser extension into Documents and open its folder")
        self.ext_btn.set_visible(bool(app.browser_extensions))
        for b in (self.open_btn, self.ext_btn, self.main_btn):
            buttons.append(b)

        if wide:   # banner: icon · name/summary · chip · buttons · menu, in one line
            card.add_css_class("app-card-wide")
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True,
                           valign=Gtk.Align.CENTER)
            self.summary.set_lines(1)
            text.append(name)
            text.append(self.summary)
            top.append(text)
            top.append(self.chip)
            top.append(self.progress)
            top.append(buttons)
            top.append(self.menu_btn)
            card.append(top)
        else:
            top.append(self.menu_btn)
            card.append(top)
            card.append(name)
            self.summary.set_vexpand(True)
            card.append(self.summary)
            card.append(self.chip)
            card.append(self.progress)
            card.append(buttons)
        self.sync()

    def status(self):
        """(short chip text, chip style) for the card; the full text goes into the tooltip."""
        app = self.app
        installed = core.clean_version(app.installed) if app.installed else ""
        if app.error:
            return ("Installed " + installed if installed else "Unavailable"), "error"
        if app.release is None:
            return (installed or "Checking…"), ""
        if not app.release.asset_url:
            return (installed or "No download"), ""
        if app.update_available:
            return f"{installed} → {app.release.version}", "update"
        if installed:
            return f"✓ {installed}", "ok"
        return f"{app.release.version} · {core.human_size(app.release.size)}", ""

    def sync(self):
        app, busy = self.app, self.section.win.busy
        set_hub_icon(self.icon, app)
        text, kind = self.status()
        self.chip.set_label(text)
        for k in ("ok", "update", "error"):
            self.chip.remove_css_class(k)
        if kind:
            self.chip.add_css_class(kind)
        self.set_tooltip_text(app.status_text())
        downloading = self.cancel is not None
        self.chip.set_visible(not downloading)
        self.open_btn.set_visible(bool(app.installed) and not downloading)
        self.ext_btn.set_visible(bool(app.browser_extensions) and not downloading)
        self.ext_btn.set_sensitive(not busy)
        # App Hub cannot uninstall itself while running (use apt remove app-hub).
        self.remove_item.set_visible(bool(app.installed) and app.package != "app-hub")
        self.remove_item.set_sensitive(not busy and not downloading)
        self.main_btn.remove_css_class("suggested-action")
        if downloading:
            self.main_btn.set_label("Cancel")
            self.main_btn.set_visible(True)
            self.main_btn.set_sensitive(True)
        elif app.update_available or not app.installed:
            self.main_btn.set_label("Update" if app.installed else "Install")
            self.main_btn.add_css_class("suggested-action")
            self.main_btn.set_visible(True)
            self.main_btn.set_sensitive(app.installable and not busy)
        else:
            self.main_btn.set_visible(False)

    def on_main(self):
        if self.cancel is not None:
            self.cancel.set()
        else:
            self.section.install([self.app])

    def _ensure_release(self):
        if self.app.release is None or not self.app.release.extras:
            self.app.release = core.fetch_release(self.app)

    def on_get_extension(self):
        app, win = self.app, self.section.win

        def work(log):
            self._ensure_release()
            done = core.sync_browser_extensions(app, log, force=True)
            if not done:
                return 1, "No browser extension in this release"
            _idle(self.on_open_extension)
            return 0, ""
        win.run_job(f"Get the {app.name} browser extension", work)

    def on_open_extension(self):
        path = core.browser_extension_root(self.app)
        if not os.path.isdir(path):
            return self.on_get_extension()
        Gtk.FileLauncher.new(Gio.File.new_for_path(path)).launch(self.section.win, None, None, None)

    def on_save_extension_zip(self):
        app, win = self.app, self.section.win

        def work(log):
            self._ensure_release()
            paths = core.save_browser_extension_zips(app, log=log)
            _idle(lambda: Gtk.FileLauncher.new(Gio.File.new_for_path(paths[0])).open_containing_folder(
                win, None, None, None))
            return 0, ""
        win.run_job(f"Save the {app.name} extension .zip", work)

    def on_web(self):
        url = self.app.release.url if self.app.release else self.app.repo_url
        Gtk.UriLauncher.new(url).launch(self.section.win, None, None, None)

    def set_progress(self, done, total):
        self.progress.set_visible(True)
        if total:
            self.progress.set_fraction(done / total)
            self.progress.set_text(f"{core.human_size(done)} / {core.human_size(total)}")
        else:
            self.progress.pulse()


class HubSection:
    """A grid of GitHub-release app cards with Install / Update / Open / Uninstall."""

    def __init__(self, win, title, description, apps, removable=False, on_removed=None, extra=None,
                 wide=False):
        self.win, self.apps, self.removable, self.on_removed = win, [], removable, on_removed
        self.wide = wide
        self.update_all_btn = text_button("Update All", lambda: self.install(
            [a for a in self.apps if a.update_available]), "suggested-action")
        self.update_all_btn.set_visible(False)
        self.update_all_btn.add_css_class("pill")
        header = Gtk.Box(spacing=6)
        header.append(self.update_all_btn)
        if extra:
            extra.add_css_class("pill")
            header.append(extra)
        self.flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                                min_children_per_line=1, max_children_per_line=1 if wide else 4,
                                column_spacing=12, row_spacing=12, valign=Gtk.Align.START)
        self.group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.group.append(section_header(title, description, header))
        self.group.append(self.flow)
        self.rows = {}
        self.set_apps(apps)

    def set_apps(self, apps):
        self.flow.remove_all()
        self.apps, self.rows = apps, {}
        for app in self.apps:
            self.rows[app.id] = HubCard(self, app, self.wide)
            self.flow.append(self.rows[app.id])
        self.flow.set_visible(bool(self.apps))

    def refresh(self):
        core.refresh_installed(self.apps)
        for app in self.apps:
            app.release, app.error = None, ""
        self.sync()
        def check():
            try:
                core.check_all(self.apps, lambda app: _idle(self.sync))
            except Exception as e:  # never leave cards stuck on "checking…"
                for app in self.apps:
                    if app.release is None and not app.error:
                        app.error = f"check failed ({type(e).__name__}: {e})"
                _idle(self.sync)
            _idle(self.offer_own_update)
            _idle(release_memory_soon)
        _thread(check)

    def offer_own_update(self, asked=False):
        """The pop-up for a new Reefora Hub: by itself once a day, or `asked` for with Check Now."""
        own = next((a for a in self.apps if a.section == "self" and a.update_available), None)
        if own is None or not asked and (self.win.busy or not update_offer.enabled()):
            return
        if self.win.get_visible_dialog() and not asked:     # What's New or another dialog is open: after it
            if not self.offer_waits:
                self.offer_waits = True
                GLib.timeout_add_seconds(2, self.offer_after_dialog)
            return
        release = own.release
        version = release.version
        if not asked and not update_offer.wanted(version):
            return
        direct = update_offer.can_install(own)
        dialog = Adw.AlertDialog(heading=f"Reefora Hub {version} is available",
                                 body="\n\n".join([f"You have {__version__}.",
                                                   *("•  " + n for n in update_offer.notes(release.notes))]))
        dialog.add_response("skip", "Skip This Version")
        dialog.add_response("later", "Later")
        dialog.add_response("update", "Update" if direct else "Open Download Page")
        dialog.set_close_response("later")
        dialog.set_default_response("update")
        dialog.set_response_appearance("update", Adw.ResponseAppearance.SUGGESTED)

        def answer(_dialog, response):
            if response == "skip":
                update_offer.skip(version)
            elif response == "update":
                own.release = release        # the version shown, also when a check runs meanwhile
                if direct:
                    self.win.show_page("home")      # its card shows the download
                    self.install([own])
                else:
                    Gtk.UriLauncher.new(update_offer.page(own)).launch(self.win, None, None, None)
        dialog.connect("response", answer)
        dialog.present(self.win)

    offer_waits = False

    def offer_after_dialog(self):
        if self.win.get_visible_dialog():
            return True
        self.offer_waits = False
        self.offer_own_update()
        return False

    def sync(self):
        for row in self.rows.values():
            row.sync()
        self.update_all_btn.set_visible(sum(a.update_available for a in self.apps) > 1)
        self.update_all_btn.set_sensitive(not self.win.busy)
        self.win.sync_update_everything()

    def install(self, apps):
        apps = [a for a in apps if a.installable]
        if not apps:
            return

        def work(log):
            staged = []
            for app in apps:
                row = self.rows[app.id]
                row.cancel = threading.Event()
                _idle(row.sync)
                log(f"Downloading {app.release.asset_name}")
                try:
                    staged.append((app, core.download(
                        app, lambda d, t, r=row: _idle(r.set_progress, d, t), row.cancel)))
                except core.Cancelled:
                    log(f"{app.name}: download cancelled")
                finally:
                    row.cancel = None
                    _idle(row.progress.set_visible, False)
                    _idle(row.sync)
            if not staged:
                return 0, ""
            return core.install_staged(staged, log)
        names = ", ".join(a.name for a in apps)
        self.win.run_job(f"Install {names}", work)

    def uninstall(self, app):
        if app.is_zip:
            if app.browser:
                body = (f"The folder {core.browser_extension_dir(app.browser)} is deleted. Also click Remove on "
                        f"{app.name}'s card in the browser's extensions page. Ink or settings it keeps in the "
                        "browser stay until you remove it there.")
            else:
                body = ("The extension is turned off and removed. Log out and back in to unload it."
                        + (" It is also removed from the login screen." if app.gdm else ""))
            dialog = Adw.AlertDialog(heading=f"Uninstall {app.name}?", body=body)
            dialog.add_response("cancel", "Cancel")
            dialog.add_response("remove", "Uninstall")
            dialog.set_response_appearance("remove", Adw.ResponseAppearance.DESTRUCTIVE)
            dialog.set_default_response("cancel")
            dialog.connect("response", lambda _d, r: r == "remove" and self.win.run_job(
                f"Uninstall {app.name}", lambda log: core.uninstall_extension(app, log)))
            dialog.present(self.win)
            return
        pkg = app.installed_as or app.package
        sysapp = self.win.installed.get(f"apt:{pkg}") or inventory.SysApp(
            "apt", pkg, app.name, version=app.installed or "", hub_id=app.id)
        self.win.confirm_uninstall(sysapp)

    def remove_from_library(self, app):
        library.remove(app.id)
        self.win.toast(f"{app.name} removed from {'My Apps' if app.section == 'mine' else 'the Library'}")
        if self.on_removed:
            self.on_removed()


class FavoriteRow(Adw.ActionRow):
    def __init__(self, page, recipe):
        super().__init__(title=GLib.markup_escape_text(recipe.name))
        self.page, self.recipe = page, recipe
        self.add_prefix(make_icon(recipe.icon, 40))
        box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        box.append(badge(recipe.channel, recipe.channel_label))
        self.open_btn = text_button("Open", self.on_open)
        self.install_btn = text_button("Install", lambda: page.win.install_recipe(recipe), "suggested-action")
        box.append(self.open_btn)
        box.append(self.install_btn)
        box.append(flat_button("starred-symbolic", "Remove from Favorites", lambda: page.unfavorite(recipe)))
        self.add_suffix(box)
        self.sync()

    def installed_app(self):
        return self.page.win.installed.get(self.recipe.installed_key())

    def sync(self):
        inst = self.installed_app()
        known = self.page.win.inventory_loaded
        if inst:
            state = f"Installed {inst.version}".strip()
        elif not known:
            state = "checking…"
        else:
            state = "Not installed"
        self.set_subtitle(GLib.markup_escape_text(f"{self.recipe.describe()} · {state}"))
        self.open_btn.set_visible(bool(inst and inst.desktop))
        self.install_btn.set_visible(known and not inst)
        self.install_btn.set_sensitive(not self.page.win.busy)

    def on_open(self):
        inst = self.installed_app()
        if inst:
            launch_desktop(inst.desktop)


class HomePage:
    def __init__(self, win):
        self.win = win
        catalog = core.load_catalog(include_library=False)
        self.self_hub = HubSection(win, "Reefora Hub", "This app · github.com/Hafij-DEU/Application-hub",
                                   [a for a in catalog if a.section == "self"], wide=True)
        add_btn = Gtk.Button(valign=Gtk.Align.CENTER, tooltip_text="Add your own app from GitHub")
        add_btn.set_child(Adw.ButtonContent(icon_name="list-add-symbolic", label="Add App"))
        add_btn.connect("clicked", lambda *_: AddAppDialog(win, self, "mine").present(win))
        self.add_btn = add_btn                 # shown in admin mode (set_admin)
        self.hub = HubSection(win, "My Apps", "Installed from each app's latest GitHub release",
                              self.my_apps(), on_removed=self.reload, extra=add_btn)
        self.ext_hub = HubSection(win, "Extensions",
                                  "GNOME Shell extensions · log out and back in after installing or updating",
                                  [a for a in catalog if a.section == "extension"])
        self.browser_hub = HubSection(win, "Browser extensions",
                                      "Unpacked into Documents · first time: Load unpacked in brave://extensions;"
                                      " after an update: click Reload on its card there",
                                      [a for a in catalog if a.section == "browser"])
        core.refresh_installed(self.apps)

        self.fav_group = Adw.PreferencesGroup()
        self.fav_install_btn = text_button("Install All", self.install_all_favorites)
        self.fav_install_btn.add_css_class("pill")
        self.fav_rows = []
        self.fav_empty = Adw.ActionRow(title="No favorites yet",
                                       subtitle="Star apps in All Apps or AI Install to keep them here")
        self.fav_empty.add_prefix(Gtk.Image(icon_name="non-starred-symbolic"))
        self.fav_group.add(self.fav_empty)
        self.dl_group = Adw.PreferencesGroup()
        self.dl_rows = []

        def titled(title, description, group, suffix):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            box.append(section_header(title, description, suffix))
            box.append(group)
            return box
        self.dl_box = titled("Downloads",
                             "Admin only · GitHub release downloads, including your own installs and updates",
                             self.dl_group, flat_button("view-refresh-symbolic", "Refresh counts",
                                                        self.load_downloads))
        fav_box = titled("Favorites", "Apps you starred. Install them on any machine with one click.",
                         self.fav_group, self.fav_install_btn)
        self.widget, _ = scrolled_page(self.self_hub.group, self.hub.group, self.ext_hub.group,
                                       self.browser_hub.group, self.dl_box, fav_box)
        self.set_admin(core.is_admin())
        self.reload_favorites()
        self.refresh()

    @property
    def apps(self):
        return self.self_hub.apps + self.hub.apps + self.ext_hub.apps + self.browser_hub.apps

    @staticmethod
    def my_apps():
        catalog = core.load_catalog(include_library=False)
        ids = {a.id for a in catalog}
        return [a for a in catalog if a.section not in ("self", "extension", "browser")] + [
            a for a in library.load_apps() if a.section == "mine" and a.id not in ids]

    def set_admin(self, admin):
        """Admin mode shows Add App in My Apps and the Downloads section."""
        self.add_btn.set_visible(admin)
        self.dl_box.set_visible(admin)
        if admin and not self.dl_rows:
            self.load_downloads()

    def load_downloads(self):
        for row in self.dl_rows:
            self.dl_group.remove(row)
        self.dl_rows = []
        for app in self.apps:
            row = Adw.ExpanderRow(title=GLib.markup_escape_text(app.name), subtitle="counting…")
            icon = Gtk.Image(pixel_size=32)
            set_hub_icon(icon, app)
            row.add_prefix(icon)
            self.dl_group.add(row)
            self.dl_rows.append(row)

        def fill(row, stats, error):
            if error:
                row.set_subtitle(GLib.markup_escape_text(error))
                return
            total = sum(n for _, _, n in stats)
            row.set_subtitle(f"{total} download{'' if total == 1 else 's'} · {len(stats)} "
                             f"release{'' if len(stats) == 1 else 's'}")
            for tag, date, n in stats:
                child = Adw.ActionRow(title=GLib.markup_escape_text(tag), subtitle=date)
                child.add_suffix(Gtk.Label(label=str(n), css_classes=["numeric"]))
                row.add_row(child)

        def work(pairs):
            for app, row in pairs:
                try:
                    stats, error = core.download_stats(app), ""
                except core.HubError as e:
                    stats, error = [], str(e)
                _idle(fill, row, stats, error)
        _thread(work, list(zip(self.apps, self.dl_rows)))

    def reload(self):
        """Re-read My Apps after an app was added or removed."""
        self.hub.set_apps(self.my_apps())
        self.hub.refresh()
        if hasattr(self.win, "library_page"):
            self.win.library_page.reload()   # a moved Library app may go back there

    def refresh(self):
        self.self_hub.refresh()
        self.hub.refresh()
        self.ext_hub.refresh()
        self.browser_hub.refresh()

    def sync(self):
        self.self_hub.sync()
        self.hub.sync()
        self.ext_hub.sync()
        self.browser_hub.sync()
        for row in self.fav_rows:
            row.sync()
        missing = [r for r in self.fav_rows if self.win.inventory_loaded and not r.installed_app()]
        self.fav_install_btn.set_visible(len(missing) > 1)
        self.fav_install_btn.set_sensitive(not self.win.busy)

    # favorites
    def reload_favorites(self):
        for row in self.fav_rows:
            self.fav_group.remove(row)
        self.fav_rows = [FavoriteRow(self, r) for r in favorites.load()]
        for row in self.fav_rows:
            self.fav_group.add(row)
        self.fav_empty.set_visible(not self.fav_rows)
        self.sync()

    def unfavorite(self, recipe):
        favorites.remove(recipe)
        self.win.favorites_changed()

    def install_all_favorites(self):
        todo = [r.recipe for r in self.fav_rows if not r.installed_app()]
        if todo:
            self.win.install_recipes(todo, f"Install {len(todo)} favorites")


# --------------------------------------------------------------------------
# Library: any GitHub project that publishes .deb releases, grouped by owner
# --------------------------------------------------------------------------

class LibraryPage:
    def __init__(self, win):
        self.win = win
        self.sections = []
        intro = Gtk.Label(wrap=True, xalign=0, hexpand=True, label=(
            "Apps from GitHub projects that publish .deb releases. Add a project by its GitHub "
            "link, a whole account or organization, or ask the AI by name."))
        intro.add_css_class("dim-label")
        top = Gtk.Box(spacing=8)
        top.append(intro)
        add_btn = Gtk.Button(valign=Gtk.Align.CENTER)
        add_btn.set_child(Adw.ButtonContent(icon_name="list-add-symbolic", label="Add App"))
        add_btn.add_css_class("suggested-action")
        add_btn.connect("clicked", lambda *_: AddAppDialog(win, self).present(win))
        top.append(add_btn)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        self.widget, _ = scrolled_page(top, self.box)
        self.reload()

    @property
    def apps(self):
        return [a for sec in self.sections for a in sec.apps]

    def reload(self):
        while child := self.box.get_first_child():
            self.box.remove(child)
        apps = [a for a in library.load_apps() if a.section != "mine"]
        groups = {}
        for app in apps:
            groups.setdefault(app.owner, []).append(app)
        self.sections = []
        for owner, members in groups.items():
            sec = HubSection(self.win, owner, f"github.com/{owner}", members, removable=True,
                             on_removed=self.reload)
            self.sections.append(sec)
            self.box.append(sec.group)
        if not apps:
            self.box.append(Adw.StatusPage(icon_name="view-app-grid-symbolic", title="Library is empty",
                                           description="Press Add App to add a GitHub project"))
        self.refresh()

    def refresh(self):
        for sec in self.sections:
            sec.refresh()

    def sync(self):
        for sec in self.sections:
            sec.sync()

    def after_job(self):
        for sec in self.sections:
            core.refresh_installed(sec.apps)
            sec.sync()


class AddAppDialog(Adw.Dialog):
    """Find GitHub projects with .deb releases and add them to the Library."""

    def __init__(self, win, page, section=""):
        super().__init__(title="Add to My Apps" if section == "mine" else "Add App",
                         content_width=640, content_height=560)
        self.win, self.page, self.section, self.found = win, page, section, []
        self.where = "My Apps" if section == "mine" else "the Library"
        self.entry = Gtk.SearchEntry(hexpand=True, placeholder_text=(
            "github.com/owner/repo, github.com/orgs/name, or an app name"))
        self.entry.connect("activate", lambda *_: self.search())
        self.find_btn = text_button("Find", self.search, "suggested-action")
        bar = Gtk.Box(spacing=8)
        bar.append(self.entry)
        bar.append(self.find_btn)
        hint = Gtk.Label(wrap=True, xalign=0, label=(
            "Paste a repository link, or your account link (github.com/your-name) to list all your "
            "apps at once. A repository is added if its latest release has a .deb for this computer. "
            "An app name is looked up with Gemini (AI) and every answer is checked on GitHub."))
        hint.add_css_class("dim-label")
        hint.add_css_class("caption")
        self.status = Gtk.Label(xalign=0, wrap=True)
        self.spinner = Gtk.Spinner()
        status_box = Gtk.Box(spacing=8)
        status_box.append(self.spinner)
        status_box.append(self.status)
        self.results = Adw.PreferencesGroup()
        self.add_all_btn = text_button("Add All", self.add_all, "suggested-action")
        self.add_all_btn.set_visible(False)
        self.results.set_header_suffix(self.add_all_btn)
        self.result_rows = []
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=12, margin_bottom=18,
                       margin_start=18, margin_end=18)
        for w in (bar, hint, status_box, self.results):
            body.append(w)
        tv = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=body, vexpand=True,
                                                         hscrollbar_policy=Gtk.PolicyType.NEVER))
        tv.add_top_bar(Adw.HeaderBar())
        self.set_child(tv)

    def set_status(self, text, busy=False):
        self.status.set_text(text)
        self.spinner.set_visible(busy)
        self.spinner.set_spinning(busy)

    def search(self):
        text = self.entry.get_text().strip()
        if not text:
            return
        owner, repo = library.parse_github(text)
        if not owner and not ai.api_key():
            self.set_status("Paste a GitHub link, or add a Gemini API key in Preferences to search by name.")
            return
        for row in self.result_rows:
            self.results.remove(row)
        self.result_rows, self.found = [], []
        self.add_all_btn.set_visible(False)
        self.find_btn.set_sensitive(False)
        self.set_status("Looking…", True)

        def work():
            items, notes = [], []
            try:
                known = library.known_repos()
                if owner and repo:
                    targets = [(f"{owner}/{repo}", "", "")]
                elif owner:
                    _idle(self.set_status, f"Listing projects of {owner}…", True)
                    targets = [(r["repo"], "", "") for r in library.owner_repos(owner)]
                else:
                    _idle(self.set_status, "Asking Gemini…", True)
                    targets = [(s["repo"], s.get("name", ""), s.get("summary", ""))
                               for s in ai.suggest_repos(text)]
            except Exception as e:  # HubError, or anything else: show it, don't hang on "Looking…"
                _idle(self.done, [], [str(e) if isinstance(e, core.HubError)
                                      else f"search failed ({type(e).__name__}: {e})"])
                return
            for i, (full, name, summary) in enumerate(targets, 1):
                if full.lower() in known:
                    notes.append(f"{full}: already in Reefora Hub")
                    continue
                _idle(self.set_status, f"Checking {full} ({i}/{len(targets)})…", True)
                try:
                    items.append(library.resolve_repo(full, name, summary))
                except Exception as e:  # HubError, KeyError, a malformed answer…
                    if owner and not repo:
                        continue  # most repos of an account have no .deb; don't list them all
                    notes.append(f"{full}: {e}")
            _idle(self.done, items, notes)
        _thread(work)

    def done(self, items, notes):
        self.find_btn.set_sensitive(True)
        self.found = items
        for e in items:
            row = Adw.ActionRow(title=GLib.markup_escape_text(e["name"]),
                                subtitle=GLib.markup_escape_text(
                                    f"{e['summary']}\n{e['repo']} · package {e['package']} · {e['version']}"))
            row.set_subtitle_lines(3)
            btn = text_button("Add", lambda e=e, r=row: self.add([e], [r]), "suggested-action")
            row.add_suffix(btn)
            row.add_btn = btn
            self.result_rows.append(row)
            self.results.add(row)
        for note in notes:
            row = Adw.ActionRow(title=GLib.markup_escape_text(note))
            row.add_css_class("dim-label")
            self.result_rows.append(row)
            self.results.add(row)
        self.add_all_btn.set_visible(len(items) > 1)
        n = len(items)
        known = notes and all(note.endswith("already in Reefora Hub") for note in notes)
        self.set_status(f"Found {n} app{'s' if n != 1 else ''} with a .deb release." if n
                        else "These apps are already in Reefora Hub." if known
                        else "No installable .deb release found.")

    def add(self, entries, rows):
        for r in rows:
            r.add_btn.set_sensitive(False)
            r.add_btn.set_label("Adding…")
        self.set_status("Adding…", True)

        def work():
            try:
                for e in entries:
                    library.add(library.finish_entry(dict(e), self.section))
            except Exception as e:
                _idle(failed, e)
                return
            _idle(finished)

        def failed(e):
            for r in rows:
                r.add_btn.set_sensitive(True)
                r.add_btn.set_label("Add")
            self.set_status(f"Could not add: {e}")
            self.page.reload()

        def finished():
            for r in rows:
                r.add_btn.set_label("Added")
            names = ", ".join(e["name"] for e in entries)
            self.set_status(f"Added {names} to {self.where}.")
            self.page.reload()
            self.win.toast(f"Added {names}")
        _thread(work)

    def add_all(self):
        rows = [r for r in self.result_rows if getattr(r, "add_btn", None) and r.add_btn.get_sensitive()]
        entries = [e for e, r in zip(self.found, [r for r in self.result_rows if hasattr(r, "add_btn")])
                   if r in rows]
        if entries:
            self.add(entries, rows)


# --------------------------------------------------------------------------
# All Apps: every installed app + recently uninstalled
# --------------------------------------------------------------------------

class SysAppRow(Adw.ActionRow):
    def __init__(self, page, app):
        super().__init__(title=GLib.markup_escape_text(app.name),
                         subtitle=GLib.markup_escape_text(app.subtitle()))
        self.page, self.app = page, app
        self.set_subtitle_lines(2)
        self.check = Gtk.CheckButton(valign=Gtk.Align.CENTER, visible=page.selecting,
                                     active=app.key in page.selected, sensitive=not app.protected,
                                     tooltip_text=app.protected or "Select to uninstall")
        self.check.connect("toggled", lambda b: page.select(app, b.get_active()))
        self.add_prefix(self.check)
        self.add_prefix(make_icon(app.icon, 40))
        box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        box.append(badge(app.channel, app.channel_label))
        self.update_btn = text_button("Update", lambda: page.win.update_apps([app]), "suggested-action")
        self.update_btn.set_visible(bool(app.update))
        box.append(self.update_btn)
        if app.desktop:
            box.append(flat_button("media-playback-start-symbolic", "Open",
                                   lambda: launch_desktop(app.desktop)))
        self.recipe = favorites.from_sysapp(app)
        self.star = flat_button("non-starred-symbolic", "Add to Favorites", self.toggle_star)
        self.star.set_visible(self.recipe is not None)
        box.append(self.star)
        self.trash = flat_button("user-trash-symbolic", app.protected or "Uninstall",
                                 lambda: page.win.confirm_uninstall(app))
        box.append(self.trash)
        self.add_suffix(box)
        self.search_text = f"{app.name} {app.id} {app.source}".lower()
        self.sync()

    def sync(self):
        busy = self.page.win.busy
        self.update_btn.set_sensitive(not busy)
        self.trash.set_sensitive(not busy and not self.app.protected)
        if self.recipe:
            fav = favorites.is_favorite(self.recipe.key)
            self.star.set_icon_name("starred-symbolic" if fav else "non-starred-symbolic")
            self.star.set_tooltip_text("Remove from Favorites" if fav else "Add to Favorites")

    def toggle_star(self):
        self.page.win.toggle_favorite(self.recipe)


class RemovedRow(Adw.ActionRow):
    def __init__(self, page, entry):
        super().__init__(title=GLib.markup_escape_text(entry.name))
        self.page, self.entry = page, entry
        bits = [f"removed {entry.when()}", entry.version, entry.source]
        self.set_subtitle(GLib.markup_escape_text(" · ".join(b for b in bits if b)))
        self.add_prefix(make_icon(entry.icon, 40, "package-x-generic"))
        box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        box.append(badge(entry.channel, entry.channel_label))
        self.recipe = favorites.from_removed(entry)
        self.star = flat_button("non-starred-symbolic", "Add to Favorites",
                                lambda: page.win.toggle_favorite(self.recipe))
        self.star.set_visible(self.recipe is not None)
        box.append(self.star)
        if entry.reinstall_note and entry.channel == "apt":
            # Not in any software source: let the AI look for where to get it.
            self.install_btn = text_button("Find with AI", lambda: page.win.ai_search(entry.name))
            self.install_btn.set_tooltip_text(entry.reinstall_note)
            self.ai_only = True
        else:
            self.install_btn = text_button("Install", lambda: page.win.reinstall(entry), "suggested-action")
            self.install_btn.set_tooltip_text(entry.reinstall_note or "")
            self.ai_only = False
        box.append(self.install_btn)
        self.add_suffix(box)
        self.search_text = f"{entry.name} {entry.id}".lower()
        self.sync()

    def sync(self):
        self.install_btn.set_sensitive(self.ai_only or (not self.page.win.busy and not self.entry.reinstall_note))
        if self.recipe:
            fav = favorites.is_favorite(self.recipe.key)
            self.star.set_icon_name("starred-symbolic" if fav else "non-starred-symbolic")


class AppsPage:
    FILTERS = [("all", "All channels"), ("apt", "Deb"), ("snap", "Snap"),
               ("flatpak", "Flatpak"), ("appimage", "AppImage"), ("updates", "Updates")]

    def __init__(self, win):
        self.win = win
        self.rows, self.removed_rows = [], []
        self.apps, self.removed = [], []

        bar = Gtk.Box(spacing=8)
        self.search = Gtk.SearchEntry(placeholder_text="Search installed apps", hexpand=True)
        self.search.connect("search-changed", lambda *_: self.apply_filter())
        self.filter = Gtk.DropDown.new_from_strings([label for _, label in self.FILTERS])
        self.filter.connect("notify::selected", lambda *_: self.apply_filter())
        self.select_btn = Gtk.ToggleButton(label="Select", tooltip_text="Select apps to uninstall together")
        self.select_btn.connect("toggled", lambda b: self.set_selecting(b.get_active()))
        bar.append(self.search)
        bar.append(self.filter)
        bar.append(self.select_btn)
        self.selecting, self.selected = False, set()

        self.status = Adw.ActionRow(title="Looking for installed apps…")
        self.status.add_prefix(Gtk.Spinner(spinning=True))
        self.installed_group = Adw.PreferencesGroup(title="Installed")
        self.update_all_btn = text_button("Update All", self.update_all, "suggested-action")
        self.update_all_btn.set_visible(False)
        self.installed_group.set_header_suffix(self.update_all_btn)
        self.installed_group.add(self.status)
        self.removed_group = Adw.PreferencesGroup(
            title="Recently Uninstalled",
            description=f"Apps removed in the last {history.KEEP_DAYS} days, by any tool")
        self.removed_group.set_visible(False)
        self.system_group = Adw.PreferencesGroup(
            title="System Updates", description="Other packages with updates in your software sources")
        self.system_group.set_visible(False)
        self.system_rows = []
        scrolled, _ = scrolled_page(bar, self.installed_group, self.system_group, self.removed_group)
        # Batch uninstall bar, shown in selection mode.
        self.sel_label = Gtk.Label(xalign=0, hexpand=True)
        self.sel_btn = text_button("Uninstall Selected", self.uninstall_selected, "destructive-action")
        self.sel_btn.add_css_class("pill")
        sel_bar = Gtk.Box(spacing=8, margin_top=8, margin_bottom=8, margin_start=18, margin_end=18)
        sel_bar.append(self.sel_label)
        sel_bar.append(text_button("Select None", self.clear_selection))
        sel_bar.append(self.sel_btn)
        self.sel_revealer = Gtk.Revealer(child=sel_bar, reveal_child=False,
                                         transition_type=Gtk.RevealerTransitionType.SLIDE_UP)
        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.widget.append(scrolled)
        self.widget.append(self.sel_revealer)
        self.updates = {}   # key -> (version, update), kept across quick reloads
        self.loading = False

    def load(self, check_updates=True):
        self.status.set_title("Looking for installed apps…" if not self.rows else "Refreshing…")
        self.status.set_visible(True)
        self.loading = True

        def scan(cache, catalog):
            apps = inventory.list_all(cache, catalog, updates=False)
            removed = history.recent({a.key for a in apps}, cache, catalog)
            hub_pkgs = {pkg for a in catalog for pkg in [a.package, *a.replaces]}
            return apps, removed, inventory.system_upgrades(
                cache, {a.id for a in apps if a.channel == "apt"} | hub_pkgs)

        def work():
            catalog = core.load_catalog()
            apps, removed, self.win.system_upgrades = inventory.with_apt_cache(
                lambda cache: scan(cache, catalog))
            if check_updates:
                _idle(self.show, apps, removed, False)
                inventory.apply_updates(apps, catalog)
                self.updates = {a.key: (a.version, a.update) for a in apps if a.update}
            else:
                for a in apps:
                    old = self.updates.get(a.key)
                    if old and old[0] == a.version and not a.update:
                        a.update = old[1]
            _idle(self.show, apps, removed, True)
        _thread(work)

    def show(self, apps, removed, final):
        self.apps, self.removed = apps, removed
        self.selected &= {a.key for a in apps}
        for row in self.rows:
            self.installed_group.remove(row)
        for row in self.removed_rows:
            self.removed_group.remove(row)
        self.rows = [SysAppRow(self, a) for a in apps]
        for row in self.rows:
            self.installed_group.add(row)
        self.removed_rows = [RemovedRow(self, e) for e in removed]
        for row in self.removed_rows:
            self.removed_group.add(row)
        self.removed_group.set_visible(bool(removed))
        n_up = sum(bool(a.update) for a in apps)
        self.installed_group.set_title(f"Installed ({len(apps)})")
        self.installed_group.set_description(
            (f"{n_up} update{'s' if n_up != 1 else ''} available" if n_up else "Everything is up to date")
            if final else "Checking for updates…")
        sysup = self.win.system_upgrades
        for row in self.system_rows:
            self.system_group.remove(row)
        self.system_rows = []
        for name, old, new, phased in sysup:
            note = " · staged rollout, arrives later" if phased else ""
            row = Adw.ActionRow(title=GLib.markup_escape_text(name),
                                subtitle=GLib.markup_escape_text(f"{old} → {new}{note}"))
            row.add_prefix(Gtk.Image(icon_name="package-x-generic-symbolic"))
            row.add_suffix(badge("apt", "Deb"))
            self.system_rows.append(row)
            self.system_group.add(row)
        self.system_group.set_title(f"System Updates ({len(sysup)})")
        self.system_group.set_visible(bool(sysup))
        # One button, one password: every app and system update.
        ready = n_up + sum(1 for s in sysup if not s[3])
        self.update_all_btn.set_label(f"Update All ({ready})" if ready else "Update All")
        self.update_all_btn.set_visible(final and bool(ready or sysup))
        self.status.set_visible(False)
        self.loading = not final
        if final:
            release_memory_soon()
        self.win.inventory_ready(apps)
        self.apply_filter()
        self.update_selection()

    # --- selection (batch uninstall) ---

    def set_selecting(self, on):
        self.selecting = on
        if not on:
            self.selected.clear()
        for row in self.rows:
            row.check.set_visible(on)
            row.check.set_active(row.app.key in self.selected)
        self.update_selection()

    def select(self, app, on):
        (self.selected.add if on else self.selected.discard)(app.key)
        self.update_selection()

    def clear_selection(self):
        self.selected.clear()
        for row in self.rows:
            row.check.set_active(False)
        self.update_selection()

    def update_selection(self):
        chosen = [a for a in self.apps if a.key in self.selected]
        self.sel_label.set_text(f"{len(chosen)} selected" if chosen else "Tick the apps to remove")
        self.sel_btn.set_label(f"Uninstall {len(chosen)}" if chosen else "Uninstall Selected")
        self.sel_btn.set_sensitive(bool(chosen) and not self.win.busy)
        self.sel_revealer.set_reveal_child(self.selecting)

    def uninstall_selected(self):
        chosen = [a for a in self.apps if a.key in self.selected]
        if chosen:
            self.win.confirm_uninstall(chosen)
            self.select_btn.set_active(False)

    def apply_filter(self):
        text = self.search.get_text().lower().strip()
        mode = self.FILTERS[self.filter.get_selected()][0]
        for row in self.rows:
            a = row.app
            ok = (not text or text in row.search_text) and \
                 (mode == "all" or a.channel == mode or (mode == "updates" and bool(a.update)))
            row.set_visible(ok)
        for row in self.removed_rows:
            row.set_visible((not text or text in row.search_text) and mode in ("all", row.entry.channel))

    def sync(self):
        self.update_all_btn.set_sensitive(not self.win.busy)
        for row in self.rows + self.removed_rows:
            row.sync()
        self.update_selection()

    def update_all(self):
        self.win.confirm_update_everything()


class JobDialog(Adw.Dialog):
    """Confirm a list of apps, then run the job with what it does in view: the step, download
    progress and the live log (uninstalling and Update All, as in App Hub for Windows)."""

    def __init__(self, win, title, heading, rows, extra, action, style, run, ask=None):
        super().__init__(title=title, content_width=640, content_height=600)
        self.win, self.run, self.ask = win, run, ask
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_LEFT, vexpand=True)
        tv = Adw.ToolbarView(content=self.stack)
        tv.add_top_bar(Adw.HeaderBar())
        self.set_child(tv)
        group = Adw.PreferencesGroup(title=heading)
        for row in rows:
            group.add(row)
        go = text_button(action, self.start, style)
        cancel = text_button("Cancel", self.close)
        for b in (go, cancel):
            b.add_css_class("pill")
        self.stack.add_named(self.page([group, *extra], [cancel, go]), "confirm")
        self.stack.add_named(self.work_page(), "work")

    def page(self, children, bottom):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=12, margin_bottom=12,
                      margin_start=18, margin_end=18)
        for c in children:
            box.append(c)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.append(Gtk.ScrolledWindow(child=box, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        bar = Gtk.Box(spacing=8, halign=Gtk.Align.END, margin_bottom=12, margin_start=18, margin_end=18)
        for b in bottom:
            bar.append(b)
        outer.append(bar)
        return outer

    def work_page(self):
        self.spinner = Gtk.Spinner(spinning=True)
        self.heading = Gtk.Label(xalign=0, hexpand=True, css_classes=["title-3"],
                                 ellipsize=Pango.EllipsizeMode.END)
        head = Gtk.Box(spacing=10)
        head.append(self.spinner)
        head.append(self.heading)
        self.detail = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["dim-label"])
        self.bar = Gtk.ProgressBar(visible=False, show_text=True)
        self.log_buffer = Gtk.TextBuffer()
        self.log_view = Gtk.TextView(buffer=self.log_buffer, editable=False, cursor_visible=False,
                                     wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=8, bottom_margin=8,
                                     left_margin=10, right_margin=10, css_classes=["card", "log-view"])
        frame = Gtk.ScrolledWindow(child=self.log_view, vexpand=True, min_content_height=300)
        self.close_btn = text_button("Close", self.close, "suggested-action")
        self.close_btn.add_css_class("pill")
        self.close_btn.set_visible(False)
        return self.page([head, self.detail, self.bar, frame], [self.close_btn])

    def start(self):
        if self.win.busy:
            self.win.toast("Wait for the current task to finish")
            return
        if self.ask:   # ask(go): a last question; go(*answers) starts, or it is never called
            self.ask(self.begin, self)
        else:
            self.begin()

    def begin(self, *answers):
        self.heading.set_text(self.get_title() + "…")
        self.stack.set_visible_child_name("work")
        self.set_can_close(False)
        self.run(self, *answers)

    def log(self, line):
        self.log_buffer.insert(self.log_buffer.get_end_iter(), line + "\n")
        self.log_view.scroll_to_mark(self.log_buffer.get_insert(), 0, False, 0, 0)
        text = job_step(line)
        if text:
            self.detail.set_text(text)

    def progress(self, what, done, total):
        self.bar.set_visible(True)
        if total:
            self.bar.set_fraction(done / total)
            self.bar.set_text(f"{what}: {core.human_size(done)} / {core.human_size(total)}")
        else:
            self.bar.pulse()
            self.bar.set_text(what)
        if total and done >= total:
            self.bar.set_visible(False)

    def finished(self, rc):
        self.spinner.set_spinning(False)
        self.spinner.set_visible(False)
        self.bar.set_visible(False)
        if rc == 0:
            self.heading.set_text(self.get_title() + ": done")
        elif rc in core.AUTH_CANCELLED:
            self.heading.set_text("Authentication cancelled")
        else:
            self.heading.set_text(self.get_title() + ": finished with errors")
            self.detail.set_text("See the log below for what went wrong")
        self.set_can_close(True)
        self.close_btn.set_visible(True)


def job_step(line):
    """A log line as a short 'what is happening now', or '' for noise."""
    line = line.strip()
    if not line or line.startswith("== "):
        return ""
    if line.startswith("+ "):
        line = "Running " + line[2:]
    return line[:200]


class JobBar:
    """Bar under the header while a job runs: what it is and the step it is on."""

    def __init__(self, win):
        self.widget = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN)
        box = Gtk.Box(spacing=12, css_classes=["job-bar"])
        box.append(Gtk.Spinner(spinning=True, valign=Gtk.Align.CENTER))
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER)
        self.title = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["job-title"])
        self.detail = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["dim-label"])
        texts.append(self.title)
        texts.append(self.detail)
        box.append(texts)
        box.append(text_button("Details", win.show_log))
        self.widget.set_child(box)

    def show(self, title):
        self.title.set_text(title)
        self.detail.set_text("Starting…")
        self.widget.set_reveal_child(True)

    def step(self, line):
        text = job_step(line)
        if text:
            self.detail.set_text(text)

    def hide(self):
        self.widget.set_reveal_child(False)


# --------------------------------------------------------------------------
# Updates: every pending update, one by one or all at once
# --------------------------------------------------------------------------

CHANNEL_NAMES = {"hub": "GitHub", "apt": "Deb", "snap": "Snap", "flatpak": "Flatpak"}


def notes_text(notes, limit=1500):
    """GitHub release notes as plain text for a label."""
    lines = []
    for line in notes.replace("\r", "").splitlines():
        line = line.rstrip()
        stripped = line.lstrip("#").strip() if line.startswith("#") else line
        if stripped.startswith(("* ", "- ")):
            stripped = "• " + stripped[2:]
        lines.append(stripped.replace("**", "").replace("`", ""))
    text = "\n".join(lines).strip()
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    return text if len(text) <= limit else text[:limit].rsplit("\n", 1)[0] + "\n…"


class UpdateRow(Adw.ExpanderRow):
    def __init__(self, page, pending):
        p = pending
        super().__init__(title=GLib.markup_escape_text(p.label))
        self.page, self.pending = page, p
        when = ""
        if p.kind == "hub" and p.obj.release and p.obj.release.published:
            when = " · released " + p.obj.release.published[:10]
        self.set_subtitle(GLib.markup_escape_text(f"{p.old or '?'}  →  {p.new}{when}"))
        if p.kind == "hub":
            icon = Gtk.Image(pixel_size=40)
            set_hub_icon(icon, p.obj)
        else:
            icon = make_icon(p.obj.icon, 40)
        self.add_prefix(icon)
        box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        self.progress = Gtk.ProgressBar(visible=False, valign=Gtk.Align.CENTER, width_request=110,
                                        show_text=True)
        box.append(self.progress)
        box.append(badge(p.kind, CHANNEL_NAMES[p.kind]))
        self.btn = text_button("Update", lambda: page.win.update_pending([p]), "suggested-action")
        box.append(self.btn)
        self.add_suffix(box)
        # What's new: release notes for GitHub apps, the source for the others.
        if p.kind == "hub":
            rel = p.obj.release
            body = notes_text(rel.notes) if rel.notes else "No release notes were published."
            size = f"Download {core.human_size(rel.size)} · {rel.asset_name}" if rel.size else rel.asset_name
            body = f"{body}\n\n{size}"
            link = rel.url
        else:
            src = p.obj.source or p.obj.remote or ""
            body = f"{CHANNEL_NAMES[p.kind]} package {p.obj.id}" + (f" from {src}" if src else "")
            link = ""
        lbl = Gtk.Label(label=body, xalign=0, wrap=True, selectable=True, margin_top=10,
                        margin_bottom=10, margin_start=14, margin_end=14,
                        wrap_mode=Pango.WrapMode.WORD_CHAR)
        lbl.add_css_class("release-notes")
        self.add_row(lbl)
        if link:
            web = Adw.ActionRow(title="Open release page", subtitle=GLib.markup_escape_text(link),
                                activatable=True)
            web.add_suffix(Gtk.Image(icon_name="adw-external-link-symbolic"))
            web.connect("activated", lambda *_: Gtk.UriLauncher.new(link).launch(page.win, None, None, None))
            self.add_row(web)
        self.sync()

    def sync(self):
        self.btn.set_sensitive(not self.page.win.busy)

    def set_progress(self, done, total):
        self.progress.set_visible(True)
        if total:
            self.progress.set_fraction(done / total)
            self.progress.set_text(f"{core.human_size(done)} / {core.human_size(total)}")
        else:
            self.progress.pulse()


class UpdatesPage:
    def __init__(self, win):
        self.win = win
        self.rows, self.sys_rows, self.signature = [], [], None
        self.checked_at = None

        self.check_row = Adw.ActionRow(title="Checking for updates…")
        self.check_spinner = Gtk.Spinner()
        self.check_row.add_prefix(self.check_spinner)
        self.check_btn = text_button("Check Now", self.check)
        self.check_row.add_suffix(self.check_btn)
        top = Adw.PreferencesGroup()
        top.add(self.check_row)

        self.apps_group = Adw.PreferencesGroup(
            title="App Updates", description="Click an app to see what's new")
        self.update_all_btn = text_button("Update All", win.confirm_update_everything, "suggested-action")
        self.apps_group.set_header_suffix(self.update_all_btn)
        self.sys_group = Adw.PreferencesGroup(
            title="System Updates", description="Other packages from your software sources")
        self.empty = Adw.StatusPage(icon_name="emblem-ok-symbolic", title="Everything is up to date",
                                    description="Your apps and system have no pending updates")
        self.empty.set_visible(False)
        self.widget, _ = scrolled_page(top, self.empty, self.apps_group, self.sys_group)
        self.sync()

    def check(self):
        """Check every app again: GitHub releases, then Deb, Snap and Flatpak."""
        self.checked_at = None
        self.win.home.refresh()
        self.win.library_page.refresh()
        self.win.apps_page.load()
        self.sync()

    def hub_progress(self):
        apps = self.win.hub_apps()
        done = sum(1 for a in apps if a.release is not None or a.error)
        return done, len(apps)

    def sync(self):
        win = self.win
        if not hasattr(win, "apps_page"):
            return
        pending = win.pending_updates()
        sysup = win.system_upgrades
        done, total = self.hub_progress()
        checking = done < total or win.apps_page.loading or not win.inventory_loaded
        if checking:
            if done < total:
                text = f"Checking GitHub releases… {done} of {total} apps"
            else:
                text = "Checking Deb, Snap and Flatpak apps…"
            self.check_row.set_title(text)
            self.check_row.set_subtitle(f"{len(pending)} update{'s' if len(pending) != 1 else ''} found so far")
        else:
            if self.checked_at is None:
                self.checked_at = GLib.DateTime.new_now_local()
            n = len(pending) + sum(1 for s in sysup if not s[3])
            self.check_row.set_title(f"{n} update{'s' if n != 1 else ''} available" if n
                                     else "No updates ready to install" if sysup
                                     else "Everything is up to date")
            stale = sum(1 for a in win.hub_apps() if a.release and a.release.stale)
            failed = sum(1 for a in win.hub_apps() if a.error)
            note = ""
            if stale or failed:
                note = (f" · GitHub did not answer for {stale + failed} app"
                        f"{'s' if stale + failed != 1 else ''}; sign in under Menu ▸ Preferences or try later")
            self.check_row.set_subtitle(f"Checked {total} GitHub apps and "
                                        f"{len(win.apps_page.apps)} installed apps at "
                                        + self.checked_at.format("%H:%M") + note)
        self.check_spinner.set_visible(checking)
        self.check_spinner.set_spinning(checking)
        self.check_btn.set_sensitive(not checking and not win.busy)

        signature = tuple((p.kind, p.label, p.new) for p in pending) + tuple(sysup)
        if signature != self.signature:
            self.signature = signature
            self.rebuild(pending, sysup)
        for row in self.rows:
            row.sync()
        for row, btn in self.sys_rows:
            if btn:
                btn.set_sensitive(not win.busy)
        self.update_all_btn.set_sensitive(not win.busy)
        self.update_all_btn.set_visible(len(pending) + len(self.sys_rows) > 1)
        self.empty.set_visible(not checking and not pending and not sysup)
        self.apps_group.set_visible(bool(pending))
        self.sys_group.set_visible(bool(sysup))
        win.set_updates_badge(len(pending) + sum(1 for s in sysup if not s[3]))

    def rebuild(self, pending, sysup):
        for row in self.rows:
            self.apps_group.remove(row)
        for row, _ in self.sys_rows:
            self.sys_group.remove(row)
        self.rows = [UpdateRow(self, p) for p in pending]
        for row in self.rows:
            self.apps_group.add(row)
        self.apps_group.set_title(f"App Updates ({len(pending)})")
        self.sys_rows = []
        for name, old, new, phased in sysup:
            row = Adw.ActionRow(title=GLib.markup_escape_text(name),
                                subtitle=GLib.markup_escape_text(f"{old}  →  {new}"))
            row.add_prefix(Gtk.Image(icon_name="package-x-generic-symbolic", pixel_size=24))
            box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
            box.append(badge("apt", "Deb"))
            p = updates.Pending(name, "apt", old, new, inventory.SysApp("apt", name, name, version=old,
                                                                         update=new))
            if phased:
                lbl = Gtk.Label(label="Staged rollout")
                lbl.add_css_class("dim-label")
                box.append(lbl)
                btn = text_button("Install Early", lambda p=p: self.win.update_pending([p]))
                btn.set_tooltip_text("Ubuntu rolls this update out gradually to catch problems first; "
                                     "it arrives here on its own later.")
            else:
                btn = text_button("Update", lambda p=p: self.win.update_pending([p]), "suggested-action")
            box.append(btn)
            row.add_suffix(box)
            self.sys_rows.append((row, btn))
            self.sys_group.add(row)
        self.sys_group.set_title(f"System Updates ({len(sysup)})")

    def row_for(self, app):
        return next((r for r in self.rows if r.pending.obj is app), None)


# --------------------------------------------------------------------------
# AI Install
# --------------------------------------------------------------------------

class OptionRow(Adw.ActionRow):
    def __init__(self, page, option):
        r = option.recipe
        super().__init__(title=GLib.markup_escape_text(r.describe()),
                         subtitle=GLib.markup_escape_text(("✓ " if option.verified else "✗ ") + option.status))
        self.set_title_lines(2)
        self.page, self.option = page, option
        box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        box.append(badge(r.channel, r.channel_label))
        self.star = flat_button("non-starred-symbolic", "Add to Favorites",
                                lambda: page.win.toggle_favorite(r))
        box.append(self.star)
        self.install_btn = text_button("Install", lambda: page.win.confirm_recipe(r, option.status),
                                       "suggested-action" if option.verified else None)
        box.append(self.install_btn)
        self.add_suffix(box)
        self.sync()

    def sync(self):
        self.install_btn.set_sensitive(self.option.verified and not self.page.win.busy)
        self.star.set_sensitive(self.option.verified)
        fav = favorites.is_favorite(self.option.recipe.key)
        self.star.set_icon_name("starred-symbolic" if fav else "non-starred-symbolic")


class AIPage:
    def __init__(self, win):
        self.win = win
        self.banner = Adw.Banner(title="Add a Gemini API key to search the web for install methods",
                                 button_label="Preferences")
        self.banner.connect("button-clicked", lambda *_: win.show_preferences())

        intro = Gtk.Label(wrap=True, xalign=0, label=(
            "Name an app or describe what you need. Gemini searches the web for official ways to "
            "install it, and Reefora Hub checks each answer against apt, the Snap Store, Flathub and "
            "GitHub before offering it. Commands written by the AI are never run."))
        intro.add_css_class("dim-label")
        bar = Gtk.Box(spacing=8)
        self.entry = Gtk.SearchEntry(placeholder_text="e.g. obsidian, or “a light video editor”",
                                     hexpand=True)
        self.entry.connect("activate", lambda *_: self.search())
        self.find_btn = text_button("Find", self.search, "suggested-action")
        bar.append(self.entry)
        bar.append(self.find_btn)
        self.spinner_row = Gtk.Box(spacing=8, visible=False)
        self.spinner = Gtk.Spinner()
        self.spinner_label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.spinner_row.append(self.spinner)
        self.spinner_row.append(self.spinner_label)
        self.results = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        page, _ = scrolled_page(intro, bar, self.spinner_row, self.results)
        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.widget.append(self.banner)
        self.widget.append(page)
        self.option_rows = []
        self.sync_key()

    def sync_key(self):
        self.banner.set_revealed(not ai.api_key())

    def search(self):
        query = self.entry.get_text().strip()
        if not query:
            return
        if not ai.api_key():
            self.win.show_preferences()
            return
        self.find_btn.set_sensitive(False)
        self.spinner_row.set_visible(True)
        self.spinner.set_spinning(True)
        self.spinner_label.set_text("Searching the web with Gemini…")

        def work():
            try:
                answer = ai.find(query, lambda s: _idle(self.spinner_label.set_text, s))
                _idle(self.show, answer, None)
            except core.HubError as e:
                _idle(self.show, None, str(e))
        _thread(work)

    def show(self, answer, error):
        self.find_btn.set_sensitive(True)
        self.spinner.set_spinning(False)
        self.spinner_row.set_visible(False)
        while child := self.results.get_first_child():
            self.results.remove(child)
        self.option_rows = []
        if error:
            self.win.alert("AI search failed", error)
            return
        if not answer.apps:
            self.results.append(Adw.StatusPage(icon_name="system-search-symbolic",
                                               title="Nothing found", description="Try another name"))
        for found in answer.apps:
            desc = found.summary
            notes = found.options[0].notes if found.options else ""
            if notes:
                desc += f"\nNote: {notes}"
            group = Adw.PreferencesGroup(title=GLib.markup_escape_text(found.name),
                                         description=GLib.markup_escape_text(desc))
            if found.homepage.startswith("https://"):
                group.set_header_suffix(Gtk.LinkButton(uri=found.homepage, label="Website",
                                                       valign=Gtk.Align.CENTER))
            if not found.options:
                group.add(Adw.ActionRow(title="No install method found"))
            for opt in found.options:
                row = OptionRow(self, opt)
                self.option_rows.append(row)
                group.add(row)
            self.results.append(group)
        if answer.sources:
            group = Adw.PreferencesGroup(title="Sources")
            exp = Adw.ExpanderRow(title=f"{len(answer.sources)} web pages Gemini used")
            for title, uri in answer.sources[:12]:
                row = Adw.ActionRow(title=GLib.markup_escape_text(title))
                row.add_suffix(Gtk.LinkButton(uri=uri, label="Open", valign=Gtk.Align.CENTER))
                exp.add_row(row)
            group.add(exp)
            self.results.append(group)

    def sync(self):
        for row in self.option_rows:
            row.sync()


# --------------------------------------------------------------------------
# Cleaner
# --------------------------------------------------------------------------

class CleanerPage:
    def __init__(self, win):
        self.win = win
        self.groups, self.enabled = [], {}
        intro = Gtk.Label(wrap=True, xalign=0, hexpand=True, label=(
            "Finds what uninstalled apps left behind, plus a deep clean for each browser "
            "(every row lists the folders it deletes). Your files are moved to the Trash, "
            "so you can restore them. System items need your password."))
        intro.add_css_class("dim-label")
        top = Gtk.Box(spacing=8)
        top.append(intro)
        self.scan_btn = text_button("Scan", self.scan)
        top.append(self.scan_btn)
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        self.clean_btn = Gtk.Button(label="Clean Selected", halign=Gtk.Align.CENTER)
        self.clean_btn.add_css_class("destructive-action")
        self.clean_btn.add_css_class("pill")
        self.clean_btn.connect("clicked", lambda *_: self.confirm())
        self.clean_btn.set_visible(False)
        self.widget, _ = scrolled_page(top, self.box, self.clean_btn)
        self.status = Adw.StatusPage(icon_name="user-trash-symbolic", title="Find leftovers",
                                     description="Press Scan to look for leftovers of removed apps")
        self.box.append(self.status)
        self.scanned = False

    def scan(self):
        self.scan_btn.set_sensitive(False)
        self.clean_btn.set_visible(False)
        while child := self.box.get_first_child():
            self.box.remove(child)
        self.status.set_title("Scanning…")
        self.status.set_description("Checking folders, packages, snaps and Flatpaks")
        self.box.append(self.status)

        def work():
            apps = list(self.win.installed.values()) if self.win.inventory_loaded else None
            _idle(self.show, inventory.with_apt_cache(lambda cache: cleaner.scan(apps, cache)))
        _thread(work)

    def show(self, groups):
        release_memory_soon()
        self.scanned = True
        self.scan_btn.set_sensitive(True)
        self.groups = groups
        self.enabled = {g.id: bool(g.items) for g in groups if not g.granular}
        while child := self.box.get_first_child():
            self.box.remove(child)
        total = sum(g.size for g in groups)
        count = sum(len(g.items) for g in groups)
        if not count:
            self.status.set_title("All clean")
            self.status.set_description("Nothing left behind by removed apps")
            self.box.append(self.status)
            return
        group = Adw.PreferencesGroup(title=f"Found {count} items · {core.human_size(total)}")
        for g in groups:
            group.add(self.group_row(g))
        self.box.append(group)
        self.clean_btn.set_visible(True)
        self.update_label()

    def group_row(self, g):
        exp = Adw.ExpanderRow(title=g.title, subtitle=GLib.markup_escape_text(
            f"{len(g.items)} items · {core.human_size(g.size)}\n{g.description}" if g.items
            else f"Nothing found\n{g.description}"))
        exp.set_subtitle_lines(3)
        check = Gtk.CheckButton(valign=Gtk.Align.CENTER, sensitive=bool(g.items))
        exp.add_prefix(check)
        item_checks = []
        if g.granular:
            check.set_active(bool(g.items) and all(i.selected for i in g.items))
        else:
            check.set_active(self.enabled.get(g.id, False))

        def on_group(btn):
            if g.granular:
                for i, c in zip(g.items, item_checks):
                    i.selected = btn.get_active()
                    c.set_active(btn.get_active())
            else:
                self.enabled[g.id] = btn.get_active()
            self.update_label()
        check.connect("toggled", on_group)
        exp.set_enable_expansion(bool(g.items))
        for item in g.items[:300]:
            row = Adw.ActionRow(title=GLib.markup_escape_text(item.label),
                                subtitle=GLib.markup_escape_text(item.detail))
            if item.size:
                row.add_suffix(Gtk.Label(label=core.human_size(item.size), css_classes=["dim-label"]))
            if g.granular:
                c = Gtk.CheckButton(active=item.selected, valign=Gtk.Align.CENTER)

                def on_item(btn, it=item):
                    it.selected = btn.get_active()
                    self.update_label()
                c.connect("toggled", on_item)
                row.add_prefix(c)
                row.set_activatable_widget(c)
                item_checks.append(c)
            exp.add_row(row)
        return exp

    def update_label(self):
        size = cleaner.selected_size(self.groups, self.enabled)
        self.clean_btn.set_label(f"Clean Selected ({core.human_size(size)})" if size else "Clean Selected")

    def confirm(self):
        plan, user, local = cleaner.clean_actions(self.groups, self.enabled)
        if not (plan or user or local):
            self.win.toast("Nothing selected")
            return
        lines = []
        for g in self.groups:
            n = sum(i.selected for i in g.items) if g.granular else (len(g.items) if self.enabled.get(g.id) else 0)
            if n and g.action == "browser":
                lines.append(f"• {g.title}: " + ", ".join(i.label for i in g.items if i.selected))
            elif n:
                lines.append(f"• {g.title}: {n}")
        dialog = Adw.AlertDialog(heading="Clean these leftovers?", body="\n".join(lines))
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("clean", "Clean")
        dialog.set_response_appearance("clean", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")

        def on_response(_d, resp):
            if resp == "clean":
                self.win.run_job("Clean leftovers", lambda log: inventory.execute(plan, user, local, log),
                                 lambda rc: self.scan())
        dialog.connect("response", on_response)
        dialog.present(self.win)

    def sync(self):
        self.clean_btn.set_sensitive(not self.win.busy)


# --------------------------------------------------------------------------
# Window
# --------------------------------------------------------------------------

class UsersPage:
    """Admin mode only: how many devices use each app, and who asks for Full Drive access."""

    def __init__(self, win):
        self.win = win
        self.loading = False
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        self.widget, _ = scrolled_page(self.box)
        self.show_login()

    def show(self, *widgets):
        while child := self.box.get_first_child():
            self.box.remove(child)
        for w in widgets:
            self.box.append(w)

    def show_login(self, problem=""):
        group = Adw.PreferencesGroup(
            title="App users",
            description="Type the owner password that you chose for the user counter. It is kept in "
                        "~/.config/app-hub/settings.json, readable only by you.")
        row = Adw.PasswordEntryRow(title="Password", show_apply_button=True)
        row.connect("apply", lambda r: self.login(r.get_text().strip()))
        group.add(row)
        widgets = [group]
        if problem:
            note = Gtk.Label(label=problem, xalign=0, wrap=True)
            note.add_css_class("error")
            widgets.append(note)
        self.show(*widgets)

    def login(self, text):
        if not text:
            return

        def work():
            try:
                owner.stats(text)
            except owner.OwnerError as e:
                _idle(self.show_login, str(e))
                return
            owner.set_password(text)
            owner.start_watch()
            _idle(self.load)
        _thread(work)

    def load(self):
        if self.loading:
            return
        if not owner.password():
            self.show_login()
            return
        self.loading = True

        def work():
            try:
                found = owner.stats(), owner.requests()
            except owner.WrongPassword:
                _idle(done, None, "The password was changed. Type the new one.")
            except owner.OwnerError as e:
                _idle(done, None, str(e))
            else:
                _idle(done, found, "")

        def done(found, problem):
            self.loading = False
            if not core.is_admin():
                self.lock()
            elif found:
                self.fill(*found)
            elif problem.startswith("The password"):
                self.show_login(problem)
            else:
                again = Adw.StatusPage(icon_name="network-offline-symbolic", title="No numbers", description=problem)
                again.set_child(text_button("Try again", self.load))
                again.get_child().set_halign(Gtk.Align.CENTER)
                self.show(again)
        _thread(work)

    def fill(self, stats, requests):
        of = {s: [r for r in requests if r["state"] == s] for s in ("waiting", "accepted", "declined")}
        waiting = len(of["waiting"])
        self.win.users_tab.set_badge_number(waiting)
        self.win.users_tab.set_needs_attention(waiting > 0)
        asks = Adw.PreferencesGroup(
            title="Full Drive access in Reefora Drop",
            description=f"{len(of['accepted'])} accepted. Google allows 100 people for the whole life of a project.")
        for r in of["waiting"]:
            asks.add(self.request_row(r, ("Accept", "accepted", "suggested-action"), ("Decline", "declined", None)))
        if not waiting:
            asks.add(Adw.ActionRow(title="Nobody is waiting"))
        for state, title, note, *buttons in (
                ("accepted", "Accepted", "Take back stops new sign-ins; people who are signed in stay signed in",
                 ("Take Back", "declined", None)),
                ("declined", "Declined", "Deleted after 90 days", ("Accept", "accepted", None), ("Delete", "forget", None))):
            if of[state]:
                fold = Adw.ExpanderRow(title=f"{title} ({len(of[state])})", subtitle=note)
                for r in of[state]:
                    fold.add_row(self.request_row(r, *buttons))
                asks.add(fold)
        users = Adw.PreferencesGroup(
            title="Devices that use each app",
            description="One device counts once, however often it is installed or updated. "
                        "Only versions with the counter are seen.")
        for a in sorted(stats["apps"], key=lambda a: (-a["month"], a["app"])):
            users.add(self.app_row(a))
        out = Gtk.Box(halign=Gtk.Align.CENTER)
        out.append(text_button("Forget the password on this computer", self.logout, "flat"))
        self.show(asks, users, out)

    def request_row(self, r, *buttons):
        # an address and a note come from strangers: plain text, never markup
        row = Adw.ActionRow(use_markup=False, title=r["email"], title_lines=2, subtitle_lines=4,
                            subtitle=r["asked"][:10] + (f" · {r['note']}" if r["note"] else ""))
        for label, state, style in buttons:
            row.add_suffix(text_button(label, lambda s=state: self.answer(r, s, row), style))
        return row

    def answer(self, r, state, row):
        row.set_sensitive(False)

        def work():
            try:
                owner.answer(r["id"], state)
            except owner.OwnerError as e:
                _idle(self.win.toast, str(e))
                _idle(row.set_sensitive, True)
                return
            _idle(self.load)
        _thread(work)

    @staticmethod
    def app_row(a):
        row = Adw.ExpanderRow(title=owner.app_name(a["app"]), subtitle=f"{a['today']:,} today")
        number = Gtk.Label(label=f"{a['month']:,} this month", valign=Gtk.Align.CENTER)
        number.add_css_class("chip")
        if a["month"]:
            number.add_css_class("ok")
        row.add_suffix(number)
        for title, items, key in (("System", a["systems"], "os"), ("Version", a["versions"], "version"),
                                  ("Earlier month", a["months"], "month")):
            for i in items:
                line = Adw.ActionRow(title=f"{title}: {i[key]}")
                line.add_suffix(Gtk.Label(label=f"{i['devices']:,}"))
                row.add_row(line)
        row.set_enable_expansion(bool(a["systems"] or a["months"]))
        return row

    def lock(self):
        """Admin mode is off: nothing of the page stays in the window."""
        self.win.users_tab.set_badge_number(0)
        self.win.users_tab.set_needs_attention(False)
        self.show()

    def logout(self):
        owner.set_password("")
        self.win.users_tab.set_badge_number(0)
        self.win.users_tab.set_needs_attention(False)
        self.show_login()


class Window(Adw.ApplicationWindow):
    def __init__(self, application):
        super().__init__(application=application, title="Reefora Hub", default_width=1040, default_height=740)
        self.busy = False
        self.installed = {}          # inventory key -> SysApp
        self.inventory_loaded = False
        self.system_upgrades = []    # [(package, old, new)] apt upgrades outside the app list
        self.log_buffer = Gtk.TextBuffer()

        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        # PLANNER glass look: follows Reefora Settings (~/.config/harbor/glass-apphub)
        # or this app's own choice in Preferences; switches live.
        self.look_options = None     # the Appearance rows while Preferences is open
        self.look_provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self.look_provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.look = planner_glass.Look("apphub", self.apply_look)
        Adw.StyleManager.get_default().connect("notify::dark", lambda *_: self.apply_look())
        self.apply_look()

        self.toasts = Adw.ToastOverlay()
        view = Adw.ToolbarView()
        header = Adw.HeaderBar()
        self.stack = Adw.ViewStack()
        header.set_title_widget(Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE))
        header.pack_start(flat_button("view-refresh-symbolic", "Refresh", self.refresh_current))
        header.pack_start(flat_button("document-open-symbolic", "Install a file (.deb, AppImage, Flatpak)",
                                       self.pick_deb))
        menu = Gio.Menu()
        menu.append("Install a File…", "win.install-deb")
        menu.append("Update Everything…", "win.update-everything")
        menu.append("Activity Log", "win.log")
        menu.append("Preferences", "win.preferences")
        menu.append("What's New", "app.whats-new")
        menu.append("About Reefora Hub", "app.about")
        header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu))
        self.busy_spinner = Gtk.Spinner(visible=False, tooltip_text="Working…")
        header.pack_end(self.busy_spinner)
        view.add_top_bar(header)
        # Every pending update (My Apps, Library, Deb, Snap, Flatpak), one password.
        self.everything_banner = Adw.Banner(button_label="Update Everything", revealed=False)
        self.everything_banner.connect("button-clicked", lambda *_: self.confirm_update_everything())
        view.add_top_bar(self.everything_banner)
        self.job_bar = JobBar(self)
        view.add_top_bar(self.job_bar.widget)

        for name, cb in (("log", self.show_log), ("preferences", self.show_preferences),
                         ("update-everything", self.confirm_update_everything),
                         ("install-deb", self.pick_deb)):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", lambda *_a, f=cb: f())
            self.add_action(act)

        self.home = HomePage(self)
        self.library_page = LibraryPage(self)
        self.apps_page = AppsPage(self)
        self.updates_page = UpdatesPage(self)
        self.ai_page = AIPage(self)
        self.cleaner_page = CleanerPage(self)
        self.stack.add_titled_with_icon(self.home.widget, "home", "My Apps", "starred-symbolic")
        self.updates_tab = self.stack.add_titled_with_icon(self.updates_page.widget, "updates", "Updates",
                                                           "software-update-available-symbolic")
        self.stack.add_titled_with_icon(self.library_page.widget, "library", "Library", "view-app-grid-symbolic")
        self.stack.add_titled_with_icon(self.apps_page.widget, "apps", "All Apps", "view-grid-symbolic")
        self.stack.add_titled_with_icon(self.ai_page.widget, "ai", "AI Install", "system-search-symbolic")
        self.stack.add_titled_with_icon(self.cleaner_page.widget, "cleaner", "Cleaner", "user-trash-symbolic")
        self.users_page = UsersPage(self)
        self.users_tab = self.stack.add_titled_with_icon(self.users_page.widget, "users", "Users", "system-users-symbolic")
        self.users_tab.set_visible(bool(core.admin_pin()) and core.is_admin())
        self.stack.connect("notify::visible-child-name", self.on_page)
        view.set_content(self.stack)
        view.add_bottom_bar(self.make_disk_bar())
        self.toasts.set_child(view)
        self.set_content(self.toasts)
        self.apps_page.load()
        if owner.password():
            if owner.unlocked():
                self.users_page.load()
            owner.start_watch()
        _thread(core.prune_downloads)
        self.update_disk()
        GLib.timeout_add_seconds(30, lambda: self.update_disk() or True)

    # --- free space ---

    def make_disk_bar(self):
        bar = Gtk.Box(spacing=10)
        bar.add_css_class("disk-bar")
        bar.append(Gtk.Image(icon_name="drive-harddisk-symbolic"))
        self.disk_label = Gtk.Label(xalign=0)
        bar.append(self.disk_label)
        self.disk_level = Gtk.ProgressBar(width_request=180, valign=Gtk.Align.CENTER)
        self.disk_level.add_css_class("disk-level")
        bar.append(self.disk_level)
        self.home_label = Gtk.Label(xalign=0, visible=False)
        self.home_label.add_css_class("dim-label")
        bar.append(self.home_label)
        bar.append(Gtk.Box(hexpand=True))
        clean = Gtk.Button(label="Free Up Space", tooltip_text="Open the Cleaner")
        clean.add_css_class("flat")
        clean.connect("clicked", lambda *_: self.stack.set_visible_child_name("cleaner"))
        bar.append(clean)
        return bar

    def update_disk(self):
        free, total = disk_usage("/")
        if not total:
            return
        used = 1 - free / total
        self.disk_label.set_markup(f"Ubuntu: <b>{core.human_size(free)} free</b> of {core.human_size(total)}")
        self.disk_level.set_fraction(used)
        for cls, on in (("warning", 0.85 <= used < 0.95), ("error", used >= 0.95)):
            (self.disk_level.add_css_class if on else self.disk_level.remove_css_class)(cls)
        self.disk_level.set_tooltip_text(f"{used:.0%} used ({core.human_size(total - free)})")
        home = os.path.expanduser("~")
        try:
            separate = os.stat(home).st_dev != os.stat("/").st_dev
        except OSError:
            separate = False
        if separate:
            hfree, htotal = disk_usage(home)
            self.home_label.set_text(f"Home: {core.human_size(hfree)} free of {core.human_size(htotal)}")
        self.home_label.set_visible(separate)

    # --- shared UI ---

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=4))

    def alert(self, heading, body):
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("ok", "OK")
        dialog.present(self)

    def log(self, line):
        self.log_buffer.insert(self.log_buffer.get_end_iter(), line + "\n")

    def show_log(self):
        view = Gtk.TextView(buffer=self.log_buffer, editable=False, cursor_visible=False,
                            wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=8, bottom_margin=8,
                            left_margin=12, right_margin=12)
        view.add_css_class("log-view")
        tv = Adw.ToolbarView(content=Gtk.ScrolledWindow(child=view, vexpand=True))
        tv.add_top_bar(Adw.HeaderBar())
        dialog = Adw.Dialog(title="Activity Log", content_width=760, content_height=480, child=tv)
        dialog.present(self)

    def apply_look(self):
        dark = Adw.StyleManager.get_default().get_dark()
        self.look_provider.load_from_string(self.look.css_gtk4(dark))
        if self.look_options is not None:
            self.look_options.sync()

    def show_preferences(self):
        settings = ai.load_settings()
        dialog = Adw.PreferencesDialog(title="Preferences")
        page = Adw.PreferencesPage()
        options = LookOptions(self.look)
        self.look_options = options
        dialog.connect("closed", lambda *_: setattr(self, "look_options", None))
        page.add(options.group)
        news = Adw.PreferencesGroup(title="Updates")
        at_login = Adw.SwitchRow(title="Check for updates when I log in",
                                 subtitle="Shows a notification when apps have updates; nothing keeps running",
                                 active=login_check.enabled())
        if os.path.exists(login_check.AUTOSTART):
            news.add(at_login)
        own_updates = Adw.SwitchRow(title="Check for new versions",
                                    subtitle="Once a day; a new version of Reefora Hub installs only when you press Update",
                                    active=update_offer.enabled())
        news.add(own_updates)
        now_row = Adw.ActionRow(title=f"Reefora Hub {__version__}", subtitle="Look for a new version")
        now_btn = text_button("Check Now", lambda: check_now())
        now_row.add_suffix(now_btn)
        news.add(now_row)
        page.add(news)

        def on_own_updates(*_):
            data = ai.load_settings()
            data[update_offer.SETTING] = own_updates.get_active()
            ai.save_settings(data)
        own_updates.connect("notify::active", on_own_updates)

        def check_now():
            hub = self.home.self_hub
            now_btn.set_sensitive(False)
            now_row.set_subtitle("Checking…")

            def work():
                core.check_all(hub.apps)
                _idle(checked)

            def checked():
                hub.sync()
                now_btn.set_sensitive(True)
                own = hub.apps[0]
                if own.update_available:
                    now_row.set_subtitle(f"Version {own.release.version} is available")
                    hub.offer_own_update(asked=True)
                elif own.release is None or own.error or own.release.stale:
                    now_row.set_subtitle("The check failed. Try again later")
                else:
                    now_row.set_subtitle("Reefora Hub is up to date")
            _thread(work)
        group = Adw.PreferencesGroup(
            title="AI Install (Gemini)",
            description="The key is saved in ~/.config/app-hub/settings.json, readable only by you. "
                        "The GEMINI_API_KEY environment variable overrides it.")
        key_row = Adw.PasswordEntryRow(title="Gemini API key", text=settings.get("gemini_api_key", ""))
        model_row = Adw.EntryRow(title="Model", text=settings.get("gemini_model") or ai.DEFAULT_MODEL)
        group.add(key_row)
        group.add(model_row)
        link = Adw.ActionRow(title="Get a free API key", subtitle="aistudio.google.com/apikey",
                             activatable=True)
        link.add_suffix(Gtk.Image(icon_name="adw-external-link-symbolic"))
        link.connect("activated", lambda *_: Gtk.UriLauncher.new(
            "https://aistudio.google.com/apikey").launch(self, None, None, None))
        group.add(link)
        page.add(group)
        gh = Adw.PreferencesGroup(
            title="GitHub",
            description="Optional. My Apps and the Library check for updates without it. A sign-in "
                        "raises GitHub's limit of 60 checks per hour for other GitHub apps that you add.")
        gh_login = Adw.SwitchRow(title="Use my GitHub CLI login",
                                 subtitle="Takes the token from “gh auth login” when gh is installed",
                                 active=settings.get("use_gh_login", True))
        gh_token = Adw.PasswordEntryRow(title="Personal access token (optional)",
                                        text=settings.get("github_token", ""))
        gh.add(gh_login)
        gh.add(gh_token)
        tok_link = Adw.ActionRow(title="Create a token", subtitle="github.com/settings/personal-access-tokens", activatable=True)
        tok_link.add_suffix(Gtk.Image(icon_name="adw-external-link-symbolic"))
        tok_link.connect("activated", lambda *_: Gtk.UriLauncher.new(
            "https://github.com/settings/personal-access-tokens/new").launch(self, None, None, None))
        gh.add(tok_link)
        page.add(gh)
        privacy = Adw.PreferencesGroup(title="Privacy")
        counted = Adw.SwitchRow(title=device_count.SETTING, subtitle=device_count.SETTING_HINT,
                                active=device_count.enabled(COUNT_FILE))
        counted.connect("notify::active", lambda r, _p: device_count.set_enabled(COUNT_FILE, r.get_active()))
        privacy.add(counted)
        page.add(privacy)
        if core.admin_pin():
            page.add(self.admin_group(dialog))
        dialog.add(page)

        def on_closed(*_):
            data = ai.load_settings()
            data["gemini_api_key"] = key_row.get_text().strip()
            data["gemini_model"] = model_row.get_text().strip() or ai.DEFAULT_MODEL
            data["github_token"] = gh_token.get_text().strip()
            data["use_gh_login"] = gh_login.get_active()
            data[login_check.SETTING] = at_login.get_active()
            ai.save_settings(data)
            core.forget_token()
            self.ai_page.sync_key()
        dialog.connect("closed", on_closed)
        dialog.present(self)

    def admin_group(self, dialog):
        """Preferences ▸ Admin: the admin PIN turns on Add App in My Apps."""
        group = Adw.PreferencesGroup(title="Admin",
                                     description="The admin PIN shows Add App in My Apps and the Users page on this computer.")
        pin_row = Adw.PasswordEntryRow(title="Admin PIN", show_apply_button=True)
        on_row = Adw.ActionRow(title="Admin mode is on", subtitle="Add App and the Users page are shown")
        on_row.add_prefix(Gtk.Image(icon_name="security-high-symbolic"))
        on_row.add_suffix(text_button("Lock", lambda: set_admin(False)))
        group.add(pin_row)
        group.add(on_row)

        def show():
            admin = core.is_admin()
            pin_row.set_visible(not admin)
            on_row.set_visible(admin)
            self.home.set_admin(admin)
            if not admin and self.stack.get_visible_child_name() == "users":
                self.stack.set_visible_child_name("home")
            self.users_tab.set_visible(admin)
            if not admin:
                self.users_page.lock()
            elif owner.password():
                self.users_page.load()

        def set_admin(on):
            data = ai.load_settings()
            if on:
                data["admin_unlock"] = core.admin_pin()["hash"]
            else:
                data.pop("admin_unlock", None)
            ai.save_settings(data)
            show()
            dialog.add_toast(Adw.Toast(title="Admin mode on: Add App is in My Apps" if on
                                       else "Admin mode off"))

        def apply(row):
            ok = core.check_admin_pin(row.get_text())
            row.set_text("")
            if ok:
                set_admin(True)
            else:
                dialog.add_toast(Adw.Toast(title="Wrong PIN"))
        pin_row.connect("apply", apply)
        show()
        return group

    def hub_apps(self):
        hub = list(self.home.apps) if hasattr(self, "home") else []
        if hasattr(self, "library_page"):
            hub += self.library_page.apps
        return hub

    def pending_updates(self):
        system = self.apps_page.apps if hasattr(self, "apps_page") else []
        return updates.collect(self.hub_apps(), system)

    def set_updates_badge(self, n):
        if hasattr(self, "updates_tab"):
            self.updates_tab.set_badge_number(n)
            self.updates_tab.set_needs_attention(n > 0)

    def update_pending(self, pending):
        """Update the given items (one password prompt), with download progress on their rows."""
        if self.busy or not pending:
            return

        def progress(app, done, total):
            row = self.updates_page.row_for(app)
            if row:
                _idle(row.set_progress, done, total)
        title = f"Update {pending[0].label}" if len(pending) == 1 else f"Update {len(pending)} apps"
        self.ask_open_snaps({p.obj.id: p.label for p in pending if p.kind == "snap"}, lambda mode: self.run_job(
            title, lambda log: updates.run(pending, log, progress=progress, snap_mode=mode)))

    def ask_open_snaps(self, snaps, go, parent=None):
        """snapd will not update a snap while one of its apps is open. When any in `snaps`
        ({name: label}) is open, ask: close it (and open it again after), update it anyway
        (the new version starts next time) or cancel. Then go(mode)."""
        names = inventory.running_snaps(list(snaps))
        if not names:
            go("close")
            return
        labels = [snaps[n] for n in names]
        what = labels[0] if len(labels) == 1 else ", ".join(labels[:-1]) + " and " + labels[-1]
        it = "it" if len(labels) == 1 else "them"
        dialog = Adw.AlertDialog(
            heading=f"Close {what} to update?",
            body=(f"{what} {'is' if len(labels) == 1 else 'are'} open, and a snap cannot update while "
                  f"it runs. Reefora Hub can close {it}, update {it} and open {it} again. Save your work first.\n\n"
                  f"Or update without closing: the new version starts the next time you open {it}."))
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("ignore", "Update Without Closing")
        dialog.add_response("close", "Close and Update")
        dialog.set_response_appearance("close", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("close")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, r: r != "cancel" and go(r))
        dialog.present(parent or self)

    def sync_update_everything(self):
        if not hasattr(self, "everything_banner"):
            return
        n = len(self.pending_updates())
        m = sum(1 for *_x, ph in self.system_upgrades if not ph)  # staged ones wait
        parts = []
        if n:
            parts.append(f"{n} app update{'s' if n != 1 else ''}")
        if m:
            parts.append(f"{m} system update{'s' if m != 1 else ''}")
        self.everything_banner.set_title(" and ".join(parts) + " available" if parts else "")
        on_updates = self.stack.get_visible_child_name() == "updates"
        self.everything_banner.set_revealed(bool(parts) and not self.busy and not on_updates)
        if hasattr(self, "updates_page"):
            self.updates_page.sync()

    def confirm_update_everything(self):
        pending = self.pending_updates()
        if self.busy:
            return
        rows = []
        for p in pending:
            row = Adw.ActionRow(title=GLib.markup_escape_text(p.label),
                                subtitle=GLib.markup_escape_text(f"{p.old or '?'}  →  {p.new}"))
            if p.kind == "hub":
                icon = Gtk.Image(pixel_size=36)
                set_hub_icon(icon, p.obj)
            else:
                icon = make_icon(p.obj.icon, 36)
            row.add_prefix(icon)
            row.add_suffix(badge(p.kind, CHANNEL_NAMES[p.kind]))
            rows.append(row)
        sysup = [s for s in self.system_upgrades if not s[3]]
        staged = [s for s in self.system_upgrades if s[3]]
        if sysup:
            row = Adw.ActionRow(title=f"System packages ({len(sysup)})", subtitle=GLib.markup_escape_text(
                ", ".join(s[0] for s in sysup[:12]) + (" …" if len(sysup) > 12 else "")))
            row.set_subtitle_lines(3)
            row.add_prefix(Gtk.Image(icon_name="package-x-generic-symbolic", pixel_size=36))
            row.add_suffix(badge("apt", "Deb"))
            rows.append(row)
        if not rows:
            rows.append(Adw.ActionRow(title="No updates are ready right now", subtitle=(
                "Reefora Hub refreshes the package lists and installs whatever is new.")))
        options = Adw.PreferencesGroup(title="Options")
        system = Adw.SwitchRow(title="Include system updates", subtitle="apt update + upgrade", active=True)
        early = Adw.SwitchRow(visible=bool(staged), title=(
            f"Also install {len(staged)} staged update{'s' if len(staged) != 1 else ''} early"),
            subtitle="Ubuntu rolls these out to a growing share of computers; normally they arrive later")
        system.bind_property("active", early, "sensitive", GObject.BindingFlags.SYNC_CREATE)
        options.add(system)
        options.add(early)
        note = Gtk.Label(wrap=True, xalign=0, css_classes=["dim-label", "caption"],
                         label="You enter your password once for all of them.")
        total = len(pending) + len(sysup)

        def run(dlg, mode="close"):
            def progress(app, done, size):
                _idle(dlg.progress, f"Downloading {app.name}", done, size)
                row = self.updates_page.row_for(app)
                if row:
                    _idle(row.set_progress, done, size)
            self.run_job("Update everything",
                         lambda log: updates.run(pending, log, system=system.get_active(),
                                                 phased=early.get_active(), progress=progress,
                                                 snap_mode=mode),
                         dlg.finished, also_log=dlg.log, quiet=True)
        snaps = {p.obj.id: p.label for p in pending if p.kind == "snap"}
        JobDialog(self, "Update Everything" if not total else
                  f"Install {total} Update{'s' if total != 1 else ''}",
                  "Updates", rows, [options, note], "Update All", "suggested-action", run,
                  ask=lambda go, dlg: self.ask_open_snaps(snaps, go, dlg)).present(self)

    def set_busy(self, busy):
        self.busy = busy
        self.busy_spinner.set_visible(busy)
        self.busy_spinner.set_spinning(busy)
        self.sync_update_everything()
        for page in (self.home, self.library_page, self.apps_page, self.ai_page, self.cleaner_page):
            page.sync()

    def show_page(self, name):
        """Switch to a page by its --page name (updates, my-apps, …) or stack name."""
        name = PAGES.get(name, name)
        child = self.stack.get_child_by_name(name)
        if child and self.stack.get_page(child).get_visible():
            self.stack.set_visible_child_name(name)
        elif name == "users" and owner.password():   # a click on the notification while locked
            self.toast("Unlock Admin in Preferences to see the requests")

    def on_page(self, *_):
        self.sync_update_everything()
        if self.stack.get_visible_child_name() == "cleaner" and not self.cleaner_page.scanned:
            self.cleaner_page.scan()
        if self.stack.get_visible_child_name() == "users":
            self.users_page.load()

    def refresh_current(self):
        name = self.stack.get_visible_child_name()
        if name == "home":
            self.home.refresh()
        elif name == "library":
            self.library_page.refresh()
        elif name == "apps":
            self.apps_page.load()
        elif name == "updates":
            self.updates_page.check()
        elif name == "cleaner":
            self.cleaner_page.scan()
        elif name == "users":
            self.users_page.load()

    def inventory_ready(self, apps):
        self.installed = {a.key: a for a in apps}
        self.inventory_loaded = True
        self.home.sync()
        self.sync_update_everything()

    def ai_search(self, query):
        self.stack.set_visible_child_name("ai")
        self.ai_page.entry.set_text(query)
        self.ai_page.search()

    def favorites_changed(self):
        self.home.reload_favorites()
        self.apps_page.sync()
        self.ai_page.sync()

    # --- jobs ---

    def run_job(self, title, work, done=None, also_log=None, quiet=False):
        """work(log) -> (rc, output), run in a thread; one job at a time. `also_log` gets each
        line too (a job dialog); `quiet` leaves the result to it."""
        if self.busy:
            self.toast("Wait for the current task to finish")
            return
        self.set_busy(True)
        self.log(f"== {title}")
        self.job_bar.show(title)

        def log(line):
            self.log(line)
            self.job_bar.step(line)
            if also_log:
                also_log(line)

        def thread():
            try:
                rc, out = work(lambda line: _idle(log, line))
            except core.HubError as e:
                rc, out = 1, str(e)
                _idle(self.log, out)
            except Exception as e:  # keep the window usable whatever happens
                rc, out = 1, f"{type(e).__name__}: {e}"
                _idle(self.log, out)
            _idle(self.job_done, title, rc, out, done, quiet)
        _thread(thread)

    def job_done(self, title, rc, out, done, quiet=False):
        self.set_busy(False)
        self.job_bar.hide()
        if quiet:
            pass
        elif rc == 0:
            self.toast(f"{title}: done")
        elif rc in core.AUTH_CANCELLED:
            self.toast("Authentication cancelled")
        else:
            tail = "\n".join((out or "").strip().splitlines()[-12:])
            self.alert(f"{title} failed", tail or f"exit code {rc}")
        if done:
            done(rc)
        core.clear_staging()
        release_memory_soon()
        core.refresh_installed(self.home.apps)
        self.home.sync()
        self.library_page.after_job()
        self.apps_page.load(check_updates=False)
        self.update_disk()

    # --- actions ---

    def open_hub(self, app):
        if app.is_zip:
            def work():
                try:
                    core.open_extension(app)
                except core.HubError as e:
                    _idle(self.toast, str(e))
            _thread(work)
            return
        path = f"/usr/share/applications/{app.desktop}" if app.desktop and not app.renamed else ""
        try:
            if not launch_desktop(path, app):
                self.toast(f"Could not open {app.name}")
        except core.HubError as e:
            self.toast(str(e))

    def toggle_favorite(self, recipe):
        if not recipe:
            return
        if favorites.is_favorite(recipe.key):
            favorites.remove(recipe)
            self.toast(f"{recipe.name} removed from Favorites")
        else:
            favorites.add(recipe)
            self.toast(f"{recipe.name} added to Favorites")
        self.favorites_changed()

    UNINSTALL_HOW = {
        "apt": "removed with apt",
        "snap": "snapd keeps a snapshot of its data unless you delete it",
        "flatpak": "removed from its Flatpak installation",
        "appimage": "moved into Reefora Hub's storage, so you can reinstall it from Recently Uninstalled",
    }

    def confirm_uninstall(self, apps):
        """Uninstall one app or a selection (protected apps are left out)."""
        apps = [a for a in (apps if isinstance(apps, (list, tuple)) else [apps]) if not a.protected]
        if not apps or self.busy:
            return
        rows = []
        for app in apps:
            row = Adw.ActionRow(title=GLib.markup_escape_text(app.name), subtitle=GLib.markup_escape_text(
                f"{app.subtitle()} · {self.UNINSTALL_HOW.get(app.channel, '')}"))
            row.set_subtitle_lines(3)
            row.add_prefix(make_icon(app.icon, 36))
            row.add_suffix(badge(app.channel, app.channel_label))
            rows.append(row)
        options = Adw.PreferencesGroup(title="Options")
        purge = Adw.SwitchRow(title="Also delete settings and data",
                              subtitle="Deb: purge system settings · Snap: no snapshot · Flatpak: ~/.var/app",
                              visible=any(a.channel != "appimage" for a in apps))
        options.add(purge)
        extra = Gtk.Label(wrap=True, xalign=0, visible=False)
        title = f"Uninstall {apps[0].name}" if len(apps) == 1 else f"Uninstall {len(apps)} Apps"
        dialog = JobDialog(self, title, "Apps to remove", rows, [extra, options], "Uninstall",
                           "destructive-action", lambda dlg: self.uninstall(apps, purge.get_active(), dlg))
        dialog.present(self)

        apt = [a.id for a in apps if a.channel == "apt"]

        def preview():
            more = sorted({p for pkg in apt for p in inventory.apt_removal_preview(pkg)} - set(apt))
            if more:
                _idle(show_extra, more)

        def show_extra(more):
            risky = [p for p in more if p in inventory.PROTECTED_PACKAGES or p.startswith("ubuntu-")]
            extra.set_text(f"Also removes {len(more)} package{'s' if len(more) > 1 else ''}: "
                           + ", ".join(more[:15]) + (" …" if len(more) > 15 else "")
                           + ("\n\nWarning: this includes parts of the desktop. Only continue if you are sure."
                              if risky else ""))
            if risky:
                extra.add_css_class("error")
            extra.set_visible(True)
        if apt:
            _thread(preview)

    def uninstall(self, apps, purge, dialog=None):
        apps = apps if isinstance(apps, (list, tuple)) else [apps]
        icons = {}
        for app in apps:
            icon = icon_file(app.icon) if app.icon else ""
            if not icon and app.hub_id and os.path.exists(os.path.join(ICON_DIR, f"{app.hub_id}.png")):
                icon = os.path.join(ICON_DIR, f"{app.hub_id}.png")
            icons[app.key] = icon
        actions = [inventory.uninstall_actions(app, purge) for app in apps]

        def work(log):
            rc, out = inventory.execute(*inventory.combine(actions), log)
            if rc == 0:
                for app in apps:
                    history.record(app, icons[app.key])
            return rc, out
        title = f"Uninstall {apps[0].name}" if len(apps) == 1 else f"Uninstall {len(apps)} apps"
        if dialog:
            self.run_job(title, work, dialog.finished, also_log=dialog.log, quiet=True)
        else:
            self.run_job(title, work)

    def update_apps(self, apps):
        actions = []
        snaps = {a.id: a.name for a in apps if a.channel == "snap" and not a.hub_id}
        for app in apps:
            if app.hub_id:
                actions.append(favorites.install_actions(
                    favorites.Recipe("hub", app.hub_id, app.name, package=app.id)))
            elif app.id not in snaps:
                actions.append(inventory.update_actions(app))
        names = apps[0].name if len(apps) == 1 else f"{len(apps)} apps"

        def work(log, mode):
            steps, closed = inventory.snap_refresh_steps(list(snaps), mode, log)
            try:
                return inventory.execute(*inventory.combine(actions + [(steps, [], None)]), log)
            finally:
                inventory.reopen_snaps(closed)
        self.ask_open_snaps(snaps, lambda mode: self.run_job(f"Update {names}", lambda log: work(log, mode)))

    def reinstall(self, entry):
        if entry.hub_id:
            actions = favorites.install_actions(favorites.Recipe("hub", entry.hub_id, entry.name,
                                                                 package=entry.id))
        else:
            actions = history.reinstall_actions(entry)

        def work(log):
            rc, out = inventory.execute(*actions, log)
            if rc == 0:
                history.forget(entry)
            return rc, out
        self.run_job(f"Install {entry.name}", work)

    def install_recipe(self, recipe):
        self.install_recipes([recipe], f"Install {recipe.name}")

    def install_recipes(self, recipes, title):
        try:
            actions = [favorites.install_actions(r) for r in recipes]
        except core.HubError as e:
            self.alert("Cannot install", str(e))
            return
        self.run_job(title, lambda log: inventory.execute(*inventory.combine(actions), log))

    def confirm_recipe(self, recipe, status):
        third_party = recipe.channel in ("github", "deb-url", "appimage-url")
        body = f"{recipe.describe()}\n{status}"
        if third_party:
            body += ("\n\nThis comes straight from the developer, not from a store that reviews apps. "
                     "Only install it if you trust the source.")
        dialog = Adw.AlertDialog(heading=f"Install {recipe.name}?", body=body)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("install", "Install")
        dialog.set_response_appearance("install", Adw.ResponseAppearance.SUGGESTED)
        dialog.connect("response", lambda _d, r: r == "install" and self.install_recipe(recipe))
        dialog.present(self)

    # --- package files: .deb, AppImage, Flatpak ---

    def pick_deb(self):
        store = Gio.ListStore.new(Gtk.FileFilter)
        every = Gtk.FileFilter(name="All app files (.deb, AppImage, Flatpak)")
        kinds = [("Debian packages (.deb)", ["*.deb"], ["application/vnd.debian.binary-package"]),
                 ("AppImages", ["*.AppImage", "*.appimage"], ["application/vnd.appimage"]),
                 ("Flatpak bundles and refs", ["*.flatpak", "*.flatpakref"],
                  ["application/vnd.flatpak", "application/vnd.flatpak.ref"])]
        store.append(every)
        for name, patterns, mimes in kinds:
            flt = Gtk.FileFilter(name=name)
            for pat in patterns:
                flt.add_pattern(pat)
                every.add_pattern(pat)
            for mime in mimes:
                flt.add_mime_type(mime)
                every.add_mime_type(mime)
            store.append(flt)
        dialog = Gtk.FileDialog(title="Install a file", filters=store, default_filter=every)

        def done(dlg, result):
            try:
                f = dlg.open_finish(result)
            except GLib.Error:
                return
            if f and f.get_path():
                self.open_file(f.get_path())
        dialog.open(self, None, done)

    def open_file(self, path):
        kind = portable.kind_of(path)
        if kind == "appimage":
            self.open_appimage(path)
        elif kind in ("flatpak", "flatpakref"):
            self.open_flatpak(path, kind)
        else:
            self.open_deb(path)

    def _confirm_file(self, heading, body, title, work):
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("install", "Install")
        dialog.set_response_appearance("install", Adw.ResponseAppearance.SUGGESTED)
        dialog.connect("response", lambda _d, resp: resp == "install" and self.run_job(title, work))
        dialog.present(self)

    def open_appimage(self, path):
        info = portable.appimage_info(path)
        if info["tmp"]:
            shutil.rmtree(info["tmp"], ignore_errors=True)
        try:
            with open(path, "rb") as f:
                elf = f.read(4) == b"\x7fELF"
        except OSError as e:
            self.alert("Cannot read the file", str(e))
            return
        if not elf:
            self.alert("Not an AppImage", f"{path} is not an executable AppImage.")
            return
        name = info["name"] or os.path.basename(path)[:-9]
        dest = os.path.join(portable.APPIMAGE_HOME, portable.slug(name) + ".AppImage")
        version = info["version"] or portable.version_from_name(os.path.basename(path))
        action = "Replaces the copy that is there" if os.path.exists(dest) and \
            os.path.realpath(dest) != os.path.realpath(path) else "New install"
        body = (f"{info['summary']}\n\n" if info["summary"] else "") + \
            (f"Version: {version}\n" if version else "") + \
            (f"{action}\nSize: {core.human_size(os.path.getsize(path))}\n"
             f"Copied to: {dest.replace(inventory.HOME, '~', 1)}\n"
             "Gets a launcher in your app grid. No password needed.\n\n"
             "An AppImage runs with your user's full access. Only install it if you trust its source.")

        def work(log):
            try:
                portable.install_appimage(path, name, log=log)
            except (core.HubError, OSError) as e:
                log(str(e))
                return 1, str(e)
            return 0, ""
        self._confirm_file(f"Install {name}?", body, f"Install {name}", work)

    def open_flatpak(self, path, kind):
        if not shutil.which("flatpak"):
            self.alert("Flatpak is not installed", "Install it first: sudo apt install flatpak")
            return
        try:
            if kind == "flatpakref":
                ref = portable.flatpakref_info(path)
                app_id, name = ref.get("Name", ""), ref.get("Title") or ref.get("Name", "")
                source = f"From: {ref.get('Url', 'unknown')}\n"
            else:
                app_id = portable.bundle_app_id(path)
                name, source = app_id or os.path.basename(path), \
                    "Its runtime comes from Flathub (added to your Flatpaks if missing).\n"
        except core.HubError as e:
            self.alert("Not a Flatpak file", str(e))
            return
        if not app_id:
            self.alert("Not a Flatpak file", f"{path} has no Flatpak app in it.")
            return
        action = "Reinstalls or updates it" if portable.flatpak_installed(app_id) else "New install"
        body = (f"App: {app_id}\n{action}\nSize: {core.human_size(os.path.getsize(path))}\n{source}"
                "Installed for your user only, no password needed.")

        def work(log):
            try:
                portable.install_flatpak(path, log)
            except core.HubError as e:
                log(str(e))
                return 1, str(e)
            return 0, ""
        self._confirm_file(f"Install {name}?", body, f"Install {name}", work)

    def open_deb(self, path):
        r = core._run(["dpkg-deb", "-f", path, "Package", "Version", "Architecture", "Description",
                       "Installed-Size", "Maintainer"])
        if r.returncode != 0:
            self.alert("Not a .deb package", r.stderr.strip() or path)
            return
        info, key = {}, None
        for line in r.stdout.splitlines():
            if line[:1] in " \t" and key:
                continue
            key, _, value = line.partition(": ")
            info[key] = value.strip()
        pkg, ver, arch = info.get("Package", "?"), info.get("Version", "?"), info.get("Architecture", "")
        machine = core.dpkg_arch()
        foreign = core._run(["dpkg", "--print-foreign-architectures"]).stdout.split()
        if arch and arch not in ("all", machine, *foreign):
            self.alert("Wrong architecture", f"{pkg} is built for {arch}; this computer is {machine}.")
            return
        current = core.installed_version(pkg)
        if current:
            newer = core._run(["dpkg", "--compare-versions", ver, "gt", current]).returncode == 0
            action = f"Upgrades {current} → {ver}" if newer else (
                "Reinstalls the same version" if ver == current else f"Downgrades {current} → {ver}")
        else:
            action = f"New install · version {ver}"
        size = int(info.get("Installed-Size", "0") or 0) * 1024
        body = (f"{info.get('Description', '')}\n\nPackage: {pkg}\n{action}\n"
                f"Size: {core.human_size(size)}\nFrom: {info.get('Maintainer', 'unknown')}\n"
                f"File: {path}\n\nMissing dependencies are installed from your software sources.")
        dialog = Adw.AlertDialog(heading=f"Install {pkg}?", body=body)
        dialog.add_response("cancel", "Cancel")
        dialog.add_response("install", "Install")
        dialog.set_response_appearance("install", Adw.ResponseAppearance.SUGGESTED)
        dialog.connect("response", lambda _d, resp: resp == "install" and self.run_job(
            f"Install {pkg}", lambda log: core.run_helper([["install-deb", pkg, path]], log)))
        dialog.present(self)


# `app-hub --page NAME` and the app.show-page action: page name -> stack page.
PAGES = {"updates": "updates", "my-apps": "home", "library": "library",
         "all-apps": "apps", "ai": "ai", "cleaner": "cleaner", "users": "users"}


class WhatsNewDialog(Adw.Dialog):
    """The last releases, one card each; the latest is open, older ones open with a click."""

    def __init__(self):
        super().__init__(title="What's New", content_width=560, content_height=620)
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        cards = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=12, margin_bottom=24,
                        margin_start=18, margin_end=18)
        tags = whats_new.tags_new()
        for i, release in enumerate(whats_new.releases()):
            card = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
            card.add_css_class("boxed-list")
            head = Adw.ExpanderRow(title=f"Version {release['version']}", subtitle=release["date"], expanded=i == 0)
            for change in release["changes"]:
                head.add_row(self.change_row(change, tags and i == 0))
            card.append(head)
            cards.append(card)
        view.set_content(Gtk.ScrolledWindow(child=cards, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        self.set_child(view)

    @staticmethod
    def change_row(change, new):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=10, margin_bottom=10,
                      margin_start=14, margin_end=14)
        labels = Gtk.Box(spacing=6)
        kind = Gtk.Label(label=change["type"])
        kind.add_css_class("chip")
        labels.append(kind)
        if new:
            tag = Gtk.Label(label="NEW")
            tag.add_css_class("new-tag")
            labels.append(tag)
        box.append(labels)
        box.append(Gtk.Label(label=change["text"], xalign=0, wrap=True))
        return Gtk.ListBoxRow(child=box, activatable=False)


class Application(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        # Light/dark and accent come from the system settings.
        self.get_style_manager().set_color_scheme(Adw.ColorScheme.DEFAULT)
        about = Gio.SimpleAction.new("about", None)
        about.connect("activate", self.on_about)
        self.add_action(about)
        news = Gio.SimpleAction.new("whats-new", None)
        news.connect("activate", self.on_whats_new)
        self.add_action(news)
        # Exported on D-Bus, so a second `app-hub --page X` (or
        # `gapplication action io.github.hafij_bge.AppHub show-page "'updates'"`)
        # switches the running window.
        show = Gio.SimpleAction.new("show-page", GLib.VariantType.new("s"))
        show.connect("activate", lambda _a, param: self.show_page(param.get_string()))
        self.add_action(show)
        self.start_page = None   # --page for the first window
    def window(self):
        return self.get_active_window() or Window(self)

    def show_page(self, name):
        win = self.window()
        win.show_page(name)
        win.present()

    counting = False

    def do_activate(self):
        win = self.window()
        if self.start_page:
            win.show_page(self.start_page)
            self.start_page = None
        win.present()
        if whats_new.first_start():
            self.on_whats_new()
        if not self.counting:
            self.counting = True
            device_count.start("reefora-hub", __version__, COUNT_FILE)

    def do_open(self, files, _n, _hint):
        win = self.window()
        win.present()
        for f in files:
            path = f.get_path()
            if path and (path.endswith(".deb") or portable.kind_of(path)):
                GLib.idle_add(lambda p=path: win.open_file(p) and False)
                break

    def on_whats_new(self, *_):
        WhatsNewDialog().present(self.get_active_window())

    def on_about(self, *_):
        about = Adw.AboutDialog(
            application_name="Reefora Hub", application_icon=APP_ID, version=__version__,
            developer_name="Md. Hafijur Rahman", website="https://github.com/Hafij-DEU/Application-hub",
            comments="Install, update and uninstall apps from any channel, find install methods "
                     "with AI and clean up leftovers.\n\nDeveloped by Md. Hafijur Rahman.\n"
                     "GitHub: https://github.com/Hafij-DEU/Application-hub\n\n"
                     "This app was generated with AI. Developer support may not be available.",
            license_type=Gtk.License.GPL_3_0,
        )
        about.add_legal_section(
            "Third-party software",
            None,
            Gtk.License.CUSTOM,
            "PyGObject, GTK 4, libadwaita and polkit (LGPL-2.1+); python-apt, dpkg and apt (GPL-2.0+). "
            "Library app icons from storytold repositories (Apache-2.0). "
            "Full list: THIRD_PARTY_NOTICES.md in the GitHub repository.",
        )
        about.present(self.get_active_window())


def run(argv=None, page=None):
    core.limit_malloc_arenas()
    app = Application()
    if page:
        # If App Hub is already running, ask it to show the page (run() then
        # raises its window); otherwise this process opens on that page.
        try:
            app.register(None)
        except GLib.Error as e:
            print(f"app-hub: {e.message}", file=sys.stderr)
            return 1
        if app.get_is_remote():
            app.activate_action("show-page", GLib.Variant("s", page))
        else:
            app.start_page = page
    return app.run(["app-hub", *(argv or [])])

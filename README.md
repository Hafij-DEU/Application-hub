<div align="center">

<img src="data/io.github.hafij_bge.AppHub.svg" width="112" alt="Reefora Hub icon">

# Reefora Hub

*Formerly App Hub.*

**One window to install, update and remove every app on Ubuntu:** GitHub releases, apt, Snap,
Flatpak and AppImage, with a single password prompt for everything.

[![Latest release](https://img.shields.io/github/v/release/Hafij-DEU/Application-hub?label=release&color=3584e4)](https://github.com/Hafij-DEU/Application-hub/releases/latest)
![Ubuntu 24.04+ · Debian 13](https://img.shields.io/badge/Ubuntu_24.04+_·_Debian_13-E95420?logo=ubuntu&logoColor=white)
![GTK 4 + libadwaita](https://img.shields.io/badge/GTK_4-libadwaita-4a86cf?logo=gnome&logoColor=white)
![Python 3.10+](https://img.shields.io/badge/Python-3.10+-3776ab?logo=python&logoColor=white)

[**Download**](https://github.com/Hafij-DEU/Application-hub/releases/latest) ·
[Features](#features) · [Install](#install) · [Command line](#command-line) · [How it works](#how-it-works)

<img src="docs/screenshots/my-apps.png" width="820" alt="Reefora Hub showing My Apps">

</div>

## Features

| | |
|---|---|
| **My Apps** | App cards with icon, status and one button: installs and updates apps straight from their latest GitHub release, plus GNOME Shell extensions in its **Extensions** group. |
| **Updates** | Checks GitHub, Deb, Snap, Flatpak and system packages, and lists every pending update with old → new version and release notes. Update one app, or everything at once. The tab shows how many updates are waiting. |
| **Library** | Any GitHub project with `.deb` releases, as cards grouped by owner. Starts with 13 creative apps from [storytold](https://github.com/storytold) (PhotoCraft, VectorCraft, FilmCraft, …). Add more by link, by account, or by name with AI. |
| **All Apps** | Every installed desktop app with its channel (Deb, Snap, Flatpak, AppImage). Update, open, star or uninstall each one. **Recently Uninstalled** brings back anything removed in the last 60 days, by any tool. |
| **AI Install** | Ask Gemini how to install an app. Every answer is checked locally (apt cache, Snap Store, Flatpak remote, GitHub) before you confirm. Commands written by the AI are never run. |
| **Cleaner** | Finds what removed apps left behind: folders in your home (moved to the Trash, not deleted), config files, unused dependencies, old snap revisions, unused Flatpak runtimes and cached `.deb` files. |

And more:

- 🔐 **One password for everything.** All root work goes into one plan, so Update Everything asks
  once. One failing app does not stop the others.
- 💽 **Free space at a glance.** The bottom bar shows free space on the Ubuntu disk (and `/home` if
  it is separate), with **Free Up Space** to open the Cleaner.
- 📦 **Install any `.deb`, AppImage or Flatpak file.** Double-click the file or use the open button.
  A `.deb` shows the version change and size, then installs with `apt`, so dependencies come
  along. An AppImage is copied to `~/Applications` and gets a launcher with its own name and icon.
  A `.flatpak` bundle or `.flatpakref` goes into your user's Flatpaks. Neither needs a password.
- ⭐ **Favorites.** Star apps, then install them all on a new machine with one click.
- 🧭 **Ubuntu staged updates.** Phased (staged-rollout) updates are listed separately and can be
  installed early if you choose.
- 🎨 **Modern, native look.** App cards with status chips (installed version, update available,
  download size) and a ⋮ menu for Release page, Uninstall and Remove. GTK 4 and libadwaita,
  following your system's light/dark style and accent color.

<table>
  <tr>
    <td><img src="docs/screenshots/updates.png" alt="Updates page"></td>
    <td><img src="docs/screenshots/cleaner.png" alt="Cleaner page"></td>
  </tr>
  <tr>
    <td align="center"><b>Updates</b>: every pending update, one by one or all at once</td>
    <td align="center"><b>Cleaner</b>: what removed apps left behind</td>
  </tr>
</table>

## Install

Run this one command. It downloads the latest release and installs it:

```bash
url=$(curl -fsSL https://api.github.com/repos/Hafij-DEU/Application-hub/releases/latest | grep -o 'https://[^"]*_all\.deb' | head -1) && curl -fL "$url" -o /tmp/app-hub.deb && sudo apt install -y /tmp/app-hub.deb
```

Or install by hand: download `app-hub_<version>_all.deb` from the
[latest release](https://github.com/Hafij-DEU/Application-hub/releases/latest), then run
`sudo apt install ./app-hub_*_all.deb`.

**AppImage:** download `App_Hub-<version>-x86_64.AppImage` from the same release, make it
executable and run it. It uses the system's Python, GTK 4, libadwaita and `python3-apt` (as the
`.deb` does), so it fits Ubuntu and Debian; the password prompt names `/usr/bin/python3` because
the root helper runs from the system Python instead of the AppImage.

**RPM:** `app-hub-<version>-1.noarch.rpm` installs on Fedora and openSUSE
(`sudo dnf install ./app-hub-*.noarch.rpm`). There is no apt or dpkg there, so `.deb` installs,
apt updates and My Apps (which ship `.deb` files) do not work; Flatpak, snap, AppImage files, the
All Apps list and AI Install do.

Requires Ubuntu 24.04 or newer, or Debian 13 (Python 3.10+, GTK 4.14+, libadwaita 1.5+).
Snap and Flatpak support turns on when `snapd` or `flatpak` is installed.
From then on, Reefora Hub updates itself from its own banner at the top of My Apps.

### Apps in My Apps

| App | What it is | Repository |
|---|---|---|
| Reefora Fetch | Fast multi-connection download manager | [Hafij-BGE/draco-dm](https://github.com/Hafij-BGE/draco-dm) |
| Reefora Scan | Scan documents with your camera and export PDF | [Hafij-DEU/Scan](https://github.com/Hafij-DEU/Scan) |
| Extendo | Use an Android tablet as a second monitor | [Hafij-BGE/Second-monitor](https://github.com/Hafij-BGE/Second-monitor) |
| Android Desk | DeX-style desktop for Android phones, no app on the phone | [Hafij-DEU/android-desk](https://github.com/Hafij-DEU/android-desk) |
| Reefora Player | Video and music player with every codec built in | [Hafij-DEU/video-player](https://github.com/Hafij-DEU/video-player) |
| Reefora Browser | Fast web browser that uses less memory | [Hafij-DEU/Reefora-Browser](https://github.com/Hafij-DEU/Reefora-Browser) |
| Toggle Internal Keyboard | Turn the laptop keyboard on/off; auto-fix stuck Shift | [Hafij-DEU/laptop-keyboard-toggle](https://github.com/Hafij-DEU/laptop-keyboard-toggle) |

### Extensions in My Apps

GNOME Shell extensions, installed from the `.zip` on each latest release. Log out and back
in after installing or updating one.

| Extension | What it is | Installed | Repository |
|---|---|---|---|
| Fusion Desk | Taskbar, start menu and widgets in one panel | For your user, no password | [Hafij-DEU/Fusion-desk-gnome-extension](https://github.com/Hafij-DEU/Fusion-desk-gnome-extension) |
| Sign-In Button | Clickable sign-in arrow on the login and lock screens | System-wide and on the login screen (asks for your password) | [Hafij-DEU/gnome-signin-button](https://github.com/Hafij-DEU/gnome-signin-button) |

### Browser extensions in My Apps

Unpacked into your Documents folder. The first time, load that folder with **Load unpacked** in `brave://extensions` or `chrome://extensions`.

| Extension | What it is | Repository |
|---|---|---|
| Reefora Tools | Ask AI, reading view, read aloud and translate in the side panel | [Hafij-DEU/reefora-tools](https://github.com/Hafij-DEU/reefora-tools) |
| Reefora PDF | Write on PDFs, with an AI sidebar | [Hafij-DEU/inkwell-pdf](https://github.com/Hafij-DEU/inkwell-pdf) |

## Setup tips

**GitHub sign-in (optional).** Update checks for My Apps and the Library go through the developer's
server, which keeps GitHub's answers for ten minutes and stores nothing about you; the files come from
GitHub itself. Other GitHub apps that you add are checked at GitHub directly, which allows 60 checks per
hour per network. Your GitHub CLI login (`gh auth login`) or a token saved in **Menu ▸ Preferences** (it
needs no permissions) raises that to 5000, and then every check goes to GitHub directly. When neither can
be reached, Reefora Hub shows its last answer and says so.

**AI Install.** Add a free Gemini API key in **Menu ▸ Preferences**
([get one here](https://aistudio.google.com/apikey)), or set `GEMINI_API_KEY`.

**Update check at login.** After you log in, Hub looks for updates of your installed apps once and shows a
notification if there are any. Turn it off in **Menu ▸ Preferences ▸ Updates**.

**Open a page directly.** `app-hub --page updates` opens the Updates page, or switches the open
window to it. The launcher's right-click menu has the same **Updates** shortcut, which the
Fusion Desk panel uses for its "App Update" item.

## Command line

Everything in the window also works from a terminal:

| Command | What it does |
|---|---|
| `app-hub` | Open the window (`--page updates\|my-apps\|library\|all-apps\|ai\|cleaner`) |
| `app-hub list [--json]` | Your GitHub apps: installed vs latest |
| `app-hub install draco` · `update [APP…]` · `remove extendo` | Manage GitHub apps and extensions (`install fusion-desk`) |
| `app-hub update-all [--apps-only] [--include-phased] [-y]` | Update everything with one password |
| `app-hub update-all --dry-run [--json]` | List pending app and system updates; install nothing |
| `app-hub apps [--channel snap] [--no-updates]` | Every installed app with channel and updates |
| `app-hub recent` | Recently uninstalled apps |
| `app-hub add owner/repo` | Add a GitHub project to the Library |
| `app-hub install-file FILE` | Install a local `.deb` (with its dependencies), `.AppImage` (to `~/Applications` with a launcher) or `.flatpak` / `.flatpakref` (your user's Flatpaks, no password); `install-deb` still works |
| `app-hub ai "pdf editor"` | Ask Gemini; every suggestion is verified |
| `app-hub favorites` | List favorite apps |

## How it works

**Root access.** Everything that needs root goes through `/usr/lib/app-hub/app-hub-helper`,
started with `pkexec` under the polkit action `io.github.hafij_bge.AppHub.manage`. The helper
takes a JSON list of steps (`install-deb`, `apt-upgrade`, `snap-refresh`, `flatpak-update`,
`install-extension`, …) and checks every package, snap, ref, channel and extension name against a
strict pattern, so nothing can be passed in as an option. `app-hub-helper --simulate PLAN` prints the commands and runs apt in
simulate mode.

**GitHub releases.** Reefora Hub picks the `.deb` asset that fits this machine (architecture first,
then a build for this exact distro version, then a generic one) and verifies its SHA-256 against
GitHub's digest or a `SHA256SUMS` file. To add a project, it reads the package name from the
`.deb` header with an HTTP range request, so nothing big is downloaded. If the newest release has
no `.deb` for this system, it offers the newest one that does. Answers are cached with ETags, so
unchanged checks don't count against the rate limit.

**GNOME Shell extensions.** Extensions come from the `.zip` on their latest release. Reefora Hub checks
that the zip holds the expected extension before installing it. A personal extension is installed
with `gnome-extensions install` (no password); a system one goes to
`/usr/share/gnome-shell/extensions` through the helper, which also lists it in
`/usr/share/gdm/dconf/95-app-hub-extensions` when it belongs on the login screen. Either way Reefora
Hub turns it on in your `enabled-extensions` setting; it loads at your next login.

**Your files.**

| Path | Contents |
|---|---|
| `~/.config/app-hub/settings.json` | Gemini key and model, GitHub token (readable only by you) |
| `~/.config/app-hub/library.json` | Apps you added, and default Library apps you removed |
| `~/.local/share/app-hub/` | Favorites, uninstall history, Library icons |
| `~/.cache/app-hub/` | GitHub answers and downloaded releases |
| `~/.local/share/gnome-shell/extensions/` | Extensions installed for your user |

## Build from source

```bash
git clone https://github.com/Hafij-DEU/Application-hub.git
cd Application-hub
./build-deb.sh          # creates dist/app-hub_<version>_all.deb
./build-appimage.sh     # dist/App_Hub-<version>-x86_64.AppImage (needs appimagetool)
./build-rpm.sh          # dist/app-hub-<version>-1.noarch.rpm (needs rpmbuild)
```

The AppImage and RPM are built by `.github/workflows/packages.yml` and attached to every
published release.

The app is plain Python in `src/app_hub/`: `gui.py` is the window, `cli.py` the terminal front
end, `core.py` the GitHub and dpkg logic, and `inventory.py` lists apps across channels.
`src/app-hub-helper` is the root helper, `src/catalog.json` lists the My Apps apps and extensions,
and `src/library-default.json` the default Library.

## Credits

The Library's default app icons (PhotoCraft, VectorCraft, FilmCraft, LightCraft, PdfCraft,
EffectCraft, DesignCraft, WordCraft, DeckCraft, GridCraft, CADCraft, SoundCraft, FigCraft) come from
the [storytold](https://github.com/storytold) repositories and are used under the Apache License 2.0.

## Privacy

Once a day the app tells the developer that one more device uses it: the app's version, the system and a
code that changes every month. No name, file or address is stored, and nothing is sent on the first day.
**Preferences › Privacy › Count this device** turns it off.

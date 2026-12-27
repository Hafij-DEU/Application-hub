"""When Reefora Hub offers its own new version in a pop-up: once a day, never a skipped version.
Nothing here needs GTK or the network."""

import json
import os
import re
import time

from . import ai, core

STATE = os.path.join(os.path.dirname(core.SETTINGS), "update-offer.json")
SETTING = "check_own_updates"
DAY = 24 * 3600


def enabled():
    return ai.load_settings().get(SETTING, True) is not False


def _state():
    try:
        with open(STATE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(**values):
    try:
        os.makedirs(os.path.dirname(STATE), mode=0o700, exist_ok=True)
        with open(STATE + ".tmp", "w", encoding="utf-8") as f:
            json.dump({**_state(), **values}, f)
        os.replace(STATE + ".tmp", STATE)
    except OSError:
        pass


def wanted(version, now=None):
    """Whether to show the pop-up for `version` now; the time is remembered."""
    now = time.time() if now is None else now
    state = _state()
    shown = state.get("shown")
    if state.get("skipped") == version:
        return False
    if state.get("version") == version and isinstance(shown, (int, float)) and 0 <= now - shown < DAY:
        return False
    _save(version=version, shown=now)
    return True


def skip(version):
    _save(skipped=version)


def can_install(app):
    """The installer is a file of this repository's release, and GitHub gives its SHA-256."""
    rel = app.release
    return bool(rel and rel.asset_url.startswith(f"https://github.com/{app.repo}/releases/download/")
                and re.fullmatch(r"[0-9a-fA-F]{64}", rel.sha256 or ""))


def page(app):
    return f"https://github.com/{app.repo}/releases/tag/{app.release.tag}"


def notes(text, limit=8):
    """The bullet lines of the release notes as plain text."""
    lines = (line.strip() for line in (text or "").splitlines())
    return [re.sub(r"\*\*|`", "", line[2:]).strip() for line in lines if line.startswith(("- ", "* "))][:limit]

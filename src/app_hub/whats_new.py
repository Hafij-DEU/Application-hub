"""What's new: the last releases from changelog.json, and when to show them.

changelog.json ships inside the app, newest release first. Every version bump adds its
entry there first. Nothing here needs GTK or the network.
"""

import json
import os
import time

from . import __version__, core

CHANGELOG = os.path.join(core.LIB_DIR, "changelog.json")
# The version whose What's new was shown last, and when that version was first started.
STATE = os.path.join(os.path.dirname(core.SETTINGS), "whats-new.json")
SHOWN = 4                        # releases in the list
NEW_FOR = 3 * 24 * 60 * 60       # seconds the red NEW tags stay
TYPES = ("New", "Improved", "Fixed", "Removed")


def releases():
    """[{"version", "date", "changes": [{"type", "text"}]}], newest first."""
    try:
        with open(CHANGELOG, encoding="utf-8") as f:
            return json.load(f)[:SHOWN]
    except (OSError, ValueError):
        return []


def _state():
    try:
        with open(STATE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def first_start(now=None):
    """True once per version: on its first start, which is also remembered."""
    if _state().get("version") == __version__:
        return False
    try:
        os.makedirs(os.path.dirname(STATE), mode=0o700, exist_ok=True)
        with open(STATE + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"version": __version__, "since": time.time() if now is None else now}, f)
        os.replace(STATE + ".tmp", STATE)
    except OSError:
        return False             # it could not be remembered, so it would open at every start
    return True


def tags_new(now=None):
    """Whether the latest release still carries its red NEW tags."""
    state = _state()
    since = state.get("since")
    if state.get("version") != __version__ or not isinstance(since, (int, float)):
        return False
    return 0 <= (time.time() if now is None else now) - since < NEW_FOR

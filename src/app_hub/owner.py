"""For the developer of the apps: how many devices use each app, and who asks for Full Drive
access in Reefora Drop. The numbers come from the counter (device_count.py sends to it), which
gives them only to somebody with the owner's password.

The password is kept with the other keys in settings.json, readable only by this user. With
one there, `app-hub owner-watch` looks for new requests and shows a notification; it is started
at login and when the password is typed, and ends by itself when the password is removed. It goes
on while admin mode is locked, but then the notification does not say who asks.
"""

import fcntl
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

from . import ai, core
from .device_count import SERVER

SETTING = "owner_password"
FOLDER = os.path.dirname(core.SETTINGS)
SEEN = os.path.join(FOLDER, "requests-seen.json")   # ids that were in a notification already
LOCK = os.path.join(FOLDER, "owner-watch.lock")
EVERY = 15 * 60
STEP = 30            # removing the password ends the watcher within this time


class OwnerError(Exception):
    pass


class WrongPassword(OwnerError):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The password goes to the counter only."""

    def redirect_request(self, *_a, **_k):
        return None


def password():
    return ai.load_settings().get(SETTING, "")


def unlocked():
    """Admin mode is on: the PIN was typed on this computer."""
    return bool(core.admin_pin()) and core.is_admin()


def set_password(text):
    data = ai.load_settings()
    if text:
        data[SETTING] = text
    else:
        data.pop(SETTING, None)
    ai.save_settings(data)


def _call(path, body=None, key=None, server=SERVER):
    key = key or password()
    if not key:
        raise WrongPassword("no password")
    try:
        header = f"Bearer {key}"
        header.encode("latin-1")
    except UnicodeEncodeError:
        raise WrongPassword("Wrong password") from None
    req = urllib.request.Request(
        server + path, data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": header, "User-Agent": "app-hub"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise WrongPassword("Wrong password") from None
        raise OwnerError(f"The counter answered {e.code}") from None
    except (OSError, ValueError):
        raise OwnerError("The counter does not answer. Check the internet connection.") from None


def stats(key=None):
    return _call("/v1/stats", key=key)


def requests():
    return _call("/v1/drive/requests")["requests"]


def answer(request_id, state):
    """state: accepted, declined, or forget to delete the request."""
    _call("/v1/drive/answer", {"id": request_id, "state": state})


def app_name(app):
    return app.replace("-", " ").title().replace("Pdf", "PDF")


# --- the notification -----------------------------------------------------

def _seen():
    try:
        with open(SEEN, encoding="utf-8") as f:
            return set(json.load(f))
    except (OSError, ValueError, TypeError):
        return set()


def new_requests(items):
    """The waiting requests that no notification showed yet."""
    seen = _seen()
    return [r for r in items if r["state"] == "waiting" and r["id"] not in seen]


def remember(items):
    """Marks what waits now as shown; answered requests drop out of the file."""
    os.makedirs(FOLDER, mode=0o700, exist_ok=True)
    with open(SEEN + ".tmp", "w", encoding="utf-8") as f:
        json.dump([r["id"] for r in items if r["state"] == "waiting"], f)
    os.replace(SEEN + ".tmp", SEEN)


def message(new, names=True):
    who = [r["email"] for r in new]
    title = "1 person asks for full Drive access" if len(who) == 1 else f"{len(who)} people ask for full Drive access"
    if not names:
        return title, "Unlock Admin in Reefora Hub to see who and to answer."
    more = len(who) - 3
    return title, ", ".join(who[:3]) + (f" and {more} more" if more > 0 else "")


def look(notify):
    """One look: a notification when somebody new asks."""
    items = requests()
    new = new_requests(items)
    if not new or notify(*message(new, unlocked())):
        remember(items)


def watch(sleep=time.sleep):
    """Looks every quarter of an hour while there is a password. One of these runs at a time."""
    from . import login_check
    if os.geteuid() == 0 or not password():
        return 0
    os.makedirs(FOLDER, mode=0o700, exist_ok=True)
    with open(LOCK, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return 0
        while password():
            try:
                look(lambda title, body: login_check.notify(title, body, "requests", "users"))
            except WrongPassword:
                return 0   # it was changed; the Users page asks for it again
            except OwnerError:
                pass       # offline: the next look tries again
            for _ in range(EVERY // STEP):
                sleep(STEP)
                if not password():
                    break
    return 0


def start_watch():
    """Starts the watcher as a process of its own, so it goes on when the window closes."""
    subprocess.Popen([sys.executable, "-m", "app_hub", "owner-watch"], start_new_session=True,
                     cwd="/", env={**os.environ, "PYTHONPATH": os.path.dirname(os.path.dirname(os.path.abspath(__file__)))},
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

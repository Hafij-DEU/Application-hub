import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app_hub import ai, login_check, owner


def ask(i, state="waiting"):
    return {"id": str(i), "email": f"p{i}@example.org", "note": "", "asked": "2026-12-24T10:00:00Z", "state": state}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(owner, "unlocked", lambda: True)
    monkeypatch.setattr(ai, "CONFIG", str(tmp_path / "settings.json"))
    for name in ("FOLDER", "SEEN", "LOCK"):
        monkeypatch.setattr(owner, name, str(tmp_path / name.lower()) if name != "FOLDER" else str(tmp_path))
    return tmp_path


def test_each_request_is_shown_once(folder, monkeypatch):
    items, shown = [ask(1)], []
    monkeypatch.setattr(owner, "requests", lambda: items)
    note = lambda *a: shown.append(a) or True  # noqa: E731
    owner.look(note)
    owner.look(note)
    items.append(ask(2))
    owner.look(note)
    assert shown == [("1 person asks for full Drive access", "p1@example.org"),
                     ("1 person asks for full Drive access", "p2@example.org")]


def test_a_notification_that_did_not_show_comes_again(folder, monkeypatch):
    monkeypatch.setattr(owner, "requests", lambda: [ask(1), ask(3, "accepted")])
    owner.look(lambda *_: False)
    assert [r["id"] for r in owner.new_requests(owner.requests())] == ["1"]


def test_message_for_many():
    assert owner.message([ask(i) for i in range(5)]) == (
        "5 people ask for full Drive access", "p0@example.org, p1@example.org, p2@example.org and 2 more")


def test_password_is_kept_private_and_removed(folder):
    ai.save_settings({"github_token": "keep"})
    owner.set_password("pw")
    assert owner.password() == "pw"
    assert (folder / "settings.json").stat().st_mode & 0o077 == 0
    owner.set_password("")
    assert ai.load_settings() == {"github_token": "keep"}


def test_watch_ends_without_password(folder, monkeypatch):
    calls = []
    monkeypatch.setattr(owner, "look", lambda _n: calls.append(1))
    assert owner.watch() == 0 and not calls
    owner.set_password("pw")
    monkeypatch.setattr(owner.os, "geteuid", lambda: 1000)
    owner.watch(sleep=lambda _s: owner.set_password(""))
    assert calls == [1]


def test_locked_admin_still_notifies_without_names(folder, monkeypatch):
    shown, calls = [], []
    monkeypatch.setattr(owner, "requests", lambda: [ask(1)])
    monkeypatch.setattr(owner, "unlocked", lambda: False)
    owner.look(lambda *a: shown.append(a) or True)
    assert shown[0][0] == "1 person asks for full Drive access" and "p1" not in shown[0][1]
    monkeypatch.setattr(owner, "look", lambda _n: calls.append(1))
    monkeypatch.setattr(owner.os, "geteuid", lambda: 1000)
    owner.set_password("pw")
    owner.watch(sleep=lambda _s: owner.set_password(""))
    assert calls == [1]


def test_the_server_answers(folder):
    class Counter(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/moved":
                self.send_response(302)
                self.send_header("Location", "/v1/stats")
                self.end_headers()
                return
            ok = self.headers["Authorization"] == "Bearer pw"
            self.send_response(200 if ok else 401)
            self.end_headers()
            self.wfile.write(json.dumps({"apps": []}).encode())

        def log_message(self, *_a):
            pass
    server = HTTPServer(("127.0.0.1", 0), Counter)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    at = f"http://127.0.0.1:{server.server_port}"
    assert owner._call("/v1/stats", key="pw", server=at) == {"apps": []}
    for wrong in ("no", "şifre€"):
        with pytest.raises(owner.WrongPassword):
            owner._call("/v1/stats", key=wrong, server=at)
    with pytest.raises(owner.OwnerError, match="302"):
        owner._call("/moved", key="pw", server=at)
    server.shutdown()
    server.server_close()
    with pytest.raises(owner.OwnerError, match="does not answer"):
        owner._call("/v1/stats", key="pw", server=at)


def test_notification_opens_its_page():
    assert login_check.notify.__defaults__ == ("updates", "updates")
    assert owner.app_name("reefora-pdf") == "Reefora PDF"

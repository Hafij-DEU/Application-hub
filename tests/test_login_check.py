import json
from types import SimpleNamespace as App

from app_hub import ai, cli, core, login_check


def app(name, update=False, error="", stale=0, installed="1"):
    return App(name=name, update_available=update, error=error, installed=installed, release=App(stale=stale))


def test_message_names_the_apps():
    assert login_check.message([app("Reefora Fetch")]) == ("1 app update", "Reefora Fetch")
    title, body = login_check.message([app(n) for n in "ABCDEFG"])
    assert (title, body) == ("7 app updates", "A, B, C, D, E and 2 more")


def test_only_installed_apps_are_asked(monkeypatch):
    asked = []
    apps = [app("A", update=True), app("B"), app("C", update=True, installed="")]
    monkeypatch.setattr(core, "load_catalog", lambda: apps)
    monkeypatch.setattr(core, "refresh_installed", lambda a: None)
    monkeypatch.setattr(core, "check_all", lambda a: asked.extend(x.name for x in a))
    assert [a.name for a in login_check.pending()] == ["A"]
    assert asked == ["A", "B"]


def test_waits_for_the_network(monkeypatch):
    apps, waits = [app("A", error="offline")], []

    def check(a):
        if len(waits) == 2:
            a[0].error, a[0].update_available = "", True
    monkeypatch.setattr(core, "load_catalog", lambda: apps)
    monkeypatch.setattr(core, "refresh_installed", lambda a: None)
    monkeypatch.setattr(core, "check_all", check)
    assert len(login_check.pending(waits.append)) == 1
    assert len(waits) == 2


def test_gives_up_without_network(monkeypatch):
    waits = []
    monkeypatch.setattr(core, "load_catalog", lambda: [app("A", error="offline")])
    monkeypatch.setattr(core, "refresh_installed", lambda a: None)
    monkeypatch.setattr(core, "check_all", lambda a: None)
    assert login_check.pending(waits.append) == []
    assert len(waits) == login_check.TRIES - 1


def test_switch_and_silence(monkeypatch, tmp_path):
    shown, config = [], tmp_path / "settings.json"
    monkeypatch.setattr(ai, "CONFIG", str(config))
    monkeypatch.setattr(login_check, "notify", lambda *a: shown.append(a) or True)
    monkeypatch.setattr(login_check.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(login_check, "pending", lambda: [app("A", update=True)])
    assert cli.main(["login-check"]) == 0 and len(shown) == 1     # on by default
    config.write_text(json.dumps({login_check.SETTING: False}))
    assert cli.main(["login-check"]) == 0 and len(shown) == 1
    config.write_text("{}")
    monkeypatch.setattr(login_check, "pending", lambda: [])
    assert cli.main(["login-check"]) == 0 and len(shown) == 1

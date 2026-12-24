"""Renamed apps: the shown name is new, everything stored under the former name still works."""
import json

from app_hub import cleaner, core, favorites, inventory


def test_cli_finds_an_app_by_its_former_name():
    apps = core.load_catalog(include_library=False)
    found = core.find_apps(apps, ["Draco Download Manager", "Reefora Fetch", "draco-dm"])
    assert [a.id for a in found] == ["draco"] * 3


def test_a_saved_favorite_shows_the_current_name(tmp_path, monkeypatch):
    path = tmp_path / "favorites.json"
    path.write_text(json.dumps([{"channel": "hub", "id": "docscan", "name": "DocScan"},
                                {"channel": "apt", "id": "vlc", "name": "VLC"}]))
    monkeypatch.setattr(favorites, "FAVORITES", str(path))
    assert [r.name for r in favorites.load()] == ["Reefora Scan", "VLC"]


def test_folders_of_a_renamed_installed_app_stay_protected(monkeypatch):
    monkeypatch.setattr(cleaner.inventory, "_run", lambda *a, **k: core.subprocess.CompletedProcess([], 0, "", ""))
    app = inventory.SysApp("apt", "draco-dm", "Reefora Fetch", hub_id="draco")
    assert cleaner._norm("Draco Download Manager") in cleaner.installed_keys([app])

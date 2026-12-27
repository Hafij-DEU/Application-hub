"""Reefora Settings: the package win11-settings became reefora-settings."""
import pytest

from app_hub import cleaner, core, favorites, inventory

OLD, NEW = "win11-settings", "reefora-settings"


def settings():
    apps = core.load_catalog(include_library=False)
    return next(a for a in apps if a.id == "win11-settings")


def asset(name):
    return {"name": name, "browser_download_url": "https://x/" + name}


def with_state(monkeypatch, installed, package, version):
    """The app with one installed package and one published release."""
    monkeypatch.setattr(core, "installed_version", dict([installed] if installed else []).get)
    app = settings()
    core.refresh_installed([app])
    app.release = core.Release(tag=f"settings-v{version}", version=version, url="u",
                               asset_name=f"{package}_{version}_amd64.deb", asset_url="https://x/a.deb")
    return app


@pytest.mark.parametrize("installed,package,version,update", [
    ((OLD, "0.5.72"), OLD, "0.5.72", False),   # nothing new under the old name yet
    ((OLD, "0.5.71"), OLD, "0.5.72", True),
    ((OLD, "0.5.72"), NEW, "0.5.74", True),
    ((OLD, "0.5.74"), NEW, "0.5.74", True),    # same version, new name: switch
    ((NEW, "0.5.74"), NEW, "0.5.74", False),
    ((NEW, "0.5.74"), NEW, "0.5.75", True),
    ((NEW, "0.5.74~nightly20261227"), OLD, "0.5.72", False),
    ((NEW, "0.5.74~nightly20261227"), NEW, "0.5.74", True),
    (None, NEW, "0.5.74", False),
])
def test_updates_across_the_rename(monkeypatch, installed, package, version, update):
    app = with_state(monkeypatch, installed, package, version)
    assert app.installed_as == (installed[0] if installed else "")
    assert app.update_available is update


@pytest.mark.parametrize("package", [OLD, NEW])
def test_the_helper_is_told_the_package_that_is_in_the_file(monkeypatch, package):
    app = with_state(monkeypatch, None, package, "0.5.74")
    seen = []
    monkeypatch.setattr(core, "install_plan", lambda debs: seen.extend(debs) or [])
    core.root_steps([(app, "/tmp/a.deb")])
    assert seen == [(package, "/tmp/a.deb")]


@pytest.mark.parametrize("package", [OLD, NEW])
def test_a_favorite_installs_either_name(monkeypatch, tmp_path, package):
    app = with_state(monkeypatch, None, package, "0.5.74")
    release, deb = app.release, tmp_path / "a.deb"
    deb.write_text("")
    monkeypatch.setattr(core, "CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(core, "fetch_release", lambda a: release)
    monkeypatch.setattr(core, "download", lambda a: str(deb))
    recipe = favorites.Recipe(channel="hub", id=app.id, name=app.name)
    steps, _, fetch = favorites.install_actions(recipe, catalog=[app])
    fetch(lambda line: None)
    assert steps[0][:2] == ["install-deb", package]


def test_both_file_names_match_and_nightlies_stay_hidden(monkeypatch):
    app = settings()
    monkeypatch.setattr(core, "dpkg_arch", lambda: "amd64")
    for name in (f"{OLD}_0.5.72_amd64.deb", f"{NEW}_0.5.74_amd64.deb"):
        assert core._pick(app, [asset("harbor-files_1_amd64.deb"), asset(name)])["name"] == name
    releases = [
        {"tag_name": "settings-v0.5.74-nightly20261227", "prerelease": True,
         "assets": [asset(f"{NEW}_0.5.74-nightly20261227_amd64.deb")]},
        {"tag_name": "settings-v0.5.72", "assets": [asset(f"{OLD}_0.5.72_amd64.deb")]},
    ]
    latest = {"tag_name": "files-v0.7.6", "assets": [asset("harbor-files_0.7.6_amd64.deb")]}
    monkeypatch.setattr(core, "_get_json",
                        lambda url, kind=None: latest if url.endswith("latest") else releases)
    assert core.fetch_release(app).tag == "settings-v0.5.72"


def test_old_name_still_finds_the_app_and_its_folder_is_kept(monkeypatch):
    apps = core.load_catalog(include_library=False)
    assert [a.id for a in core.find_apps(apps, [OLD, NEW])] == ["win11-settings"] * 2
    monkeypatch.setattr(cleaner.inventory, "_run",
                        lambda *a, **k: core.subprocess.CompletedProcess([], 0, "", ""))
    app = inventory.SysApp("apt", NEW, "Reefora Settings", hub_id="win11-settings")
    assert OLD in cleaner.installed_keys([app])      # ~/.config/win11-settings

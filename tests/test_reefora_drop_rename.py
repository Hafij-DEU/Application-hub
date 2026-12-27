"""Reefora Drop: the package meshdrop becomes reefora-drop in 0.17.0."""
import pytest

from app_hub import core

OLD, NEW = "meshdrop", "reefora-drop"


def asset(name):
    return {"name": name, "browser_download_url": "https://x/" + name}


def with_release(monkeypatch, installed, package, version):
    """Reefora Drop with one installed package and the files of its newest release."""
    monkeypatch.setattr(core, "installed_version", dict([installed]).get)
    monkeypatch.setattr(core, "dpkg_arch", lambda: "amd64")
    release = {"tag_name": f"v{version}", "assets": [
        asset(f"{package}_{version}_amd64.deb"), asset(f"{package}-extension-{version}.zip")]}
    monkeypatch.setattr(core, "_get_json", lambda url, kind=None: release)
    app = next(a for a in core.load_catalog(include_library=False) if a.id == "meshdrop")
    core.refresh_installed([app])
    app.release = core.fetch_release(app)
    return app


@pytest.mark.parametrize("installed,package,version,update", [
    ((OLD, "0.16.0"), OLD, "0.16.0", False),   # the rename is not released yet
    ((OLD, "0.16.0"), NEW, "0.17.0", True),
    ((NEW, "0.17.0"), OLD, "0.16.0", False),   # installed before the release is out
    ((NEW, "0.17.0"), NEW, "0.17.0", False),
])
def test_updates_across_the_rename(monkeypatch, installed, package, version, update):
    app = with_release(monkeypatch, installed, package, version)
    assert app.installed_as == installed[0]
    assert app.release.asset_name == f"{package}_{version}_amd64.deb"
    assert app.update_available is update


def test_the_helper_is_told_the_new_package(monkeypatch):
    app = with_release(monkeypatch, (OLD, "0.16.0"), NEW, "0.17.0")
    seen = []
    monkeypatch.setattr(core, "install_plan", lambda debs: seen.extend(debs) or [])
    core.root_steps([(app, "/tmp/a.deb")])
    assert seen == [(NEW, "/tmp/a.deb")]


@pytest.mark.parametrize("package,version", [(OLD, "0.16.0"), (NEW, "0.17.0")])
def test_the_extension_is_found_and_keeps_its_folder(monkeypatch, package, version):
    app = with_release(monkeypatch, (OLD, "0.16.0"), package, version)
    assert [(x["name"], x["folder"]) for x in app.release.extras] == [
        (f"{package}-extension-{version}.zip", "MeshDrop Browser Extension")]

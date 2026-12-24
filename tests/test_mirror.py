"""Update checks through the developer's server, and what happens when it does not answer."""
import io
import json
import urllib.error

import pytest

from app_hub import core

RELEASE = {"tag_name": "v1", "assets": []}
URL = core.API + "/repos/Hafij-DEU/harbor/releases/latest"


class Answer(io.BytesIO):
    headers = {"ETag": '"e"'}


@pytest.fixture
def web(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(core, "API_CACHE", str(tmp_path / "cache.json"))
    monkeypatch.setattr(core, "CACHE_DIR", str(tmp_path))
    if hasattr(core, "_api_mem"):
        monkeypatch.setattr(core, "_api_mem", None)
    monkeypatch.setattr(core, "_mirror_off", 0.0)
    monkeypatch.setattr(core, "github_token", lambda: "")
    down = {}

    def urlopen(req, timeout=0):
        url = req.full_url
        asked.append((url, req.get_header("Authorization")))
        for start, code in down.items():
            if url.startswith(start):
                raise urllib.error.HTTPError(url, code, "", {}, None) if code else urllib.error.URLError("no network")
        return Answer(json.dumps(RELEASE).encode())
    monkeypatch.setattr(core.urllib.request, "urlopen", urlopen)
    return asked, down


def test_without_a_login_the_server_is_asked(web):
    asked, _ = web
    assert core._get_json(URL)["tag_name"] == "v1"
    assert asked == [(core.MIRROR + "/repos/Hafij-DEU/harbor/releases/latest", None)]


def test_own_login_and_other_accounts_go_to_github(web, monkeypatch):
    asked, _ = web
    core._get_json(core.API + "/repos/torvalds/linux/releases/latest")
    monkeypatch.setattr(core, "github_token", lambda: "mine")
    core._get_json(URL)
    assert [u for u, _a in asked] == [core.API + "/repos/torvalds/linux/releases/latest", URL]
    assert asked[1][1] == "Bearer mine"


@pytest.mark.parametrize("code, again", [(0, False), (500, False), (429, False), (503, True), (404, True)])
def test_server_down_falls_back_and_is_left_alone(web, code, again):
    asked, down = web
    down[core.MIRROR] = code
    assert core._get_json(URL)["tag_name"] == "v1"
    core._get_json(URL)
    assert [u.startswith(core.MIRROR) for u, _a in asked] == [True, False] + ([True, False] if again else [False])


def test_both_down_shows_the_last_answer(web):
    _asked, down = web
    core._get_json(URL)
    down[core.MIRROR], down[core.API] = 503, 403
    old = core._get_json(URL)
    assert old["tag_name"] == "v1" and old.reason == "GitHub limit reached"

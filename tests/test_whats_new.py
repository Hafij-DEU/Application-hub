"""What's new: the data, once per version, and red NEW tags for three days."""
import datetime

import pytest

from app_hub import __version__, whats_new

DAY = 24 * 60 * 60


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    path = tmp_path / "config" / "whats-new.json"
    monkeypatch.setattr(whats_new, "STATE", str(path))
    return path


def test_the_four_newest_releases_start_with_this_version():
    shown = whats_new.releases()
    assert len(shown) == 4 and shown[0]["version"] == __version__
    dates = [datetime.date.fromisoformat(r["date"]) for r in shown]
    assert dates == sorted(dates, reverse=True)
    for release in shown:
        assert release["changes"]
        assert all(c["type"] in whats_new.TYPES and c["text"].strip() for c in release["changes"])


def test_it_opens_once_after_each_version_change(monkeypatch):
    assert whats_new.first_start()
    assert not whats_new.first_start()
    monkeypatch.setattr(whats_new, "__version__", "99.0")
    assert whats_new.first_start()
    assert not whats_new.first_start()


def test_new_tags_end_after_three_days():
    assert not whats_new.tags_new(1000)
    whats_new.first_start(1000)
    assert whats_new.tags_new(1000) and whats_new.tags_new(1000 + 3 * DAY - 1)
    assert not whats_new.tags_new(1000 + 3 * DAY)
    assert not whats_new.tags_new(999)


def test_a_broken_state_file_counts_as_not_shown(state):
    state.parent.mkdir()
    for text in ("{", "[]"):
        state.write_text(text)
        assert not whats_new.tags_new()
        assert whats_new.first_start()

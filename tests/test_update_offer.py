"""The pop-up for a new Reefora Hub: when it opens and what it may install."""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from app_hub import core, update_offer  # noqa: E402

OWN = "https://github.com/Hafij-DEU/Application-hub/releases"


class UpdateOffer(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.object(update_offer, "STATE", os.path.join(folder.name, "x", "offer.json"))
        patch.start()
        self.addCleanup(patch.stop)

    def test_once_a_day_and_never_a_skipped_version(self):
        wanted = update_offer.wanted
        self.assertTrue(wanted("1.2", now=1000))
        self.assertFalse(wanted("1.2", now=2000))
        self.assertTrue(wanted("1.3", now=2000))         # another new version
        self.assertTrue(wanted("1.3", now=2000 + update_offer.DAY))
        update_offer.skip("1.3")
        self.assertFalse(wanted("1.3", now=10 ** 9))
        self.assertTrue(wanted("1.4", now=10 ** 9))

    def test_the_switch_is_on_until_turned_off(self):
        for settings, on in (({}, True), ({update_offer.SETTING: True}, True), ({update_offer.SETTING: False}, False)):
            with mock.patch.object(update_offer.ai, "load_settings", return_value=settings):
                self.assertEqual(update_offer.enabled(), on)

    def test_only_a_checked_file_of_the_own_repository_is_installed(self):
        app = next(a for a in core.load_catalog(include_library=False) if a.section == "self")
        good = f"{OWN}/download/v9.0/app-hub_9.0_all.deb"
        for url, sha, ok in ((good, "a" * 64, True), (good, "", False), (good, "a" * 63, False),
                             ("https://example.com/app-hub_9.0_all.deb", "a" * 64, False),
                             (good.replace("Application-hub", "Application-hub-x"), "a" * 64, False)):
            app.release = core.Release(tag="v9.0", version="9.0", url="https://example.com", asset_url=url, sha256=sha)
            self.assertEqual(update_offer.can_install(app), ok, (url, sha))
        self.assertEqual(update_offer.page(app), f"{OWN}/tag/v9.0")

    def test_a_beta_is_older_than_its_release(self):
        self.assertTrue(core.is_newer("1.10.0", "1.9.0"))
        self.assertTrue(core.is_newer("1.2.0", "1.2.0-nightly.5"))
        self.assertFalse(core.is_newer("1.2.0-beta", "1.2.0"))

    def test_notes_are_the_first_eight_bullets_as_plain_text(self):
        text = "## New\r\n- **Big** `thing`\r\n* two\r\ntext\r\n" + "- more\n" * 10
        self.assertEqual(update_offer.notes(text), ["Big thing", "two"] + ["more"] * 6)
        self.assertEqual(update_offer.notes(None), [])


if __name__ == "__main__":
    unittest.main()

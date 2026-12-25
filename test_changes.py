"""Offline Bulletin workflow. No external mutation or provider account."""
from pathlib import Path
import unittest

from wollie_sdk import mini
from wollie_sdk.change_model import operation, verified

SOURCE = Path(__file__).parent / "examples" / "bulletin"


class ChangesTest(unittest.TestCase):
    def setUp(self):
        raw = mini.pack(SOURCE)
        fixture = mini.fixture_for(SOURCE)
        lab = mini.Lab("bulletin", None, ("sample", "preview"), fixture, contract=mini.CONNECTOR)
        lab.activate(raw, approved_digest=mini.digest(raw), accept_unverified=True)
        self.session = lab.bind(lab.principal)
        self.body = self.session.read("notices", connection="demo", group="club")
        for item in self.body["items"]:
            item["visibility"] = "team"

    def test_batch(self):
        draft = self.session.preview_change("demo", "update_notice", self.body)
        self.assertEqual(len(draft["rows"]), 2)
        self.assertEqual(draft["rows"][0]["before"]["visibility"], "private")
        self.assertEqual(draft["rows"][1]["after"]["recipient"], "Lee")
        spec = operation(self.session.manifest["connector"], "update_notice")
        receipt = {"request_id": "test", "status": "applied"}
        with self.assertRaises(ValueError):
            verified(spec, self.body, draft["rows"], receipt, "test", self.body)

    def test_unsafe_policy(self):
        doc = self.session.manifest
        doc["connector"]["changes"]["operations"]["update_notice"]["url"] = "https://other.example.org/post"
        with self.assertRaises(mini.Invalid):
            mini._validate(doc)

    def test_unreviewable(self):
        for bad in [{"recipient": "Other"}, {"visibility": "public"}, {"revision": True}, {"extra": True}]:
            with self.assertRaises(mini.Invalid):
                self.session.preview_change("demo", "update_notice",
                    {"group": "club", "items": [{**self.body["items"][0], **bad}]})

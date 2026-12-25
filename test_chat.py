"""Public contract checks using only local example data."""
from pathlib import Path
import unittest

from wollie_sdk import chat_model, mini

SOURCE = Path(__file__).parent / "examples" / "weather"


class ChatTest(unittest.TestCase):
    def setUp(self):
        raw = mini.pack(SOURCE)
        self.manifest = mini.verify(raw, None)["manifest"]
        fixture = mini.fixture_for(SOURCE)
        self.args = fixture["examples"][1]["args"]
        lab = mini.Lab("weather", None, ("sample", "preview"), fixture, contract=self.manifest["contract"])
        lab.activate(raw, approved_digest=mini.digest(raw), accept_unverified=True)
        self.session = lab.bind(lab.principal)

    def test_typed_tool(self):
        spec = self.manifest["chat"]["tools"]["outlook"]
        schema = chat_model.schema(spec, ["demo"])
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(self.session.read("outlook", **self.args),
                         {"days": [{"day": "Tuesday", "high": 16, "rain": True}]})
        for key, bad in [("days", True), ("days", 2.5), ("min_high", float("inf")),
                         ("wet_only", "true"), ("station", 5), ("extra", True)]:
            with self.assertRaises(mini.Invalid):
                self.session.read("outlook", **{**self.args, key: bad})

    def test_mismatch_and_extra_fields(self):
        spec = self.manifest["chat"]["tools"]["outlook"]
        with self.assertRaises(ValueError):
            chat_model.result(spec, {"days": [{"day": "Mon", "high": 22, "rain": True, "extra": 1}]})
        spec["inputs"].pop("days")
        with self.assertRaises(mini.Invalid):
            mini._validate(self.manifest)

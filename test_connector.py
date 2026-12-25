"""The example can be built and previewed without a live provider."""
from pathlib import Path
import tempfile
import unittest

from wollie_sdk import mini
from wollie_sdk.connector_model import pin, project, query
from wollie_sdk.mini_preview import preview

SOURCE = Path(__file__).parent / "examples" / "weather"


class ConnectorTest(unittest.TestCase):
    def setUp(self):
        self.raw = mini.pack(SOURCE)
        self.app = mini.verify(self.raw, None)["manifest"]
        self.policy = self.app["connector"]

    def test_pin(self):
        self.assertEqual(self.app["contract"], "mini/connector-v1")
        self.assertEqual(pin(self.policy), mini.fixture_for(SOURCE)["allow"]["pin"])
        self.assertNotIn(b"hidden", self.raw)
        self.assertNotIn(b"Monday", self.raw)
        self.policy["oauth"]["client_id"] = "another"
        self.assertNotEqual(pin(self.policy), mini.fixture_for(SOURCE)["allow"]["pin"])

    def test_read_only(self):
        self.policy["routes"]["forecast"]["method"] = "POST"
        with self.assertRaises(mini.Invalid):
            mini._validate(self.app)

    def test_fields(self):
        spec = self.policy["routes"]["forecast"]
        with self.assertRaises(ValueError):
            query(spec, {"station": "x&extra=y"})
        with self.assertRaises(ValueError):
            project(spec["result"], {"days": [{"day": "Monday"}]})

    def test_preview(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "preview.html"
            preview(SOURCE, path)
            html = path.read_text()
            self.assertIn("Monday", html)
            self.assertNotIn("hidden", html)

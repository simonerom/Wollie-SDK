"""Public format and fixture tests for the storage preview."""
import copy
from pathlib import Path
import tempfile
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from wollie_sdk import mini
from wollie_sdk.data import check_upgrade
from wollie_sdk.mini_preview import preview

SOURCE = Path(__file__).parent / "examples" / "library"


class DataTests(unittest.TestCase):
    def setUp(self):
        self.raw = mini.pack(SOURCE)
        self.app = mini.verify(self.raw, None)["manifest"]

    def test_release(self):
        key = Ed25519PrivateKey.generate()
        signed = mini.pack(SOURCE, key)
        self.assertEqual(self.app, mini.verify(signed, key.public_key())["manifest"])
        self.assertNotIn(b"The Wind in the Willows", self.raw)
        self.assertEqual(self.app["contract"], "mini/data-v1")

    def test_offline_preview(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "library.html"
            preview(SOURCE, path)
            html = path.read_text()
            self.assertIn("A Room with a View", html)
            self.assertIn("The Wind in the Willows", html)

    def test_steps(self):
        previous = copy.deepcopy(self.app)
        previous["storage"]["versions"].pop()
        previous["version"] = "1.0.0"
        check_upgrade(previous, self.app)
        self.app["storage"]["versions"][0]["books"]["year"]["type"] = "number"
        with self.assertRaises(mini.Invalid):
            check_upgrade(previous, self.app)

    def test_bad_defaults(self):
        for value in (1, "true", None, [], {}, 0):
            self.app["storage"]["versions"][1]["books"]["finished"]["default"] = value
            with self.assertRaises(mini.Invalid):
                mini._validate(self.app)

    def test_no_ambient_routes(self):
        self.app["reads"]["more"] = {"url":"https://example.test/items", "method":"GET"}
        with self.assertRaises(mini.Invalid):
            mini._validate(self.app)

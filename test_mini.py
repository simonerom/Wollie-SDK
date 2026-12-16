"""Host contract and fixture isolation without any private host sources."""
import contextlib
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from wollie_sdk import mini_cli
from wollie_sdk.mini import CONTRACT, Installation, Invalid, Lab, digest, pack, verify


class LabTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.key = Ed25519PrivateKey.generate()
        route = {"url":"https://sample.invalid/lookup","method":"POST"}
        self.config = {"contract":CONTRACT, "version":"1.0.0", "id":"demo", "name":"Test",
                       "reads":{"list":route},
                       "tools":{"list":{"description":"Read the sample list", "inputs":[]}}}
        (self.root / "index.html").write_text("<p>Test</p>")
        self.who = ("house", "teacher")
        self.host = Lab("demo", self.key.public_key(), self.who, {
            "allow":{"list":route},"connections":{"one":{"name":"One","context":{},
            "replies":[{"request":route,"body":{},"response":{"ok":True}}]}}})

    def package(self, code="return api.read('list', {});"):
        (self.root / "manifest.json").write_text(json.dumps(self.config))
        (self.root / "backend.js").write_text(code)
        return pack(self.root, self.key)

    def install(self, raw):
        self.host.activate(raw, approved_digest=digest(raw))
        return self.host.bind(self.who)

    def test_blank_sources_never_produce_a_package(self):
        for name in ("backend.js", "index.html"):
            for text in ("", " \n\t "):
                with self.subTest(name=name, text=text):
                    self.package()
                    (self.root / name).write_text(text)
                    for author in (None, self.key):
                        with self.assertRaisesRegex(Invalid, "Missing application source"):
                            pack(self.root, author)
                    (self.root / "index.html").write_text("<p>Test</p>")

    def test_cli_verifies_exact_release_with_pinned_publisher(self):
        path = self.root / "app.wollie"
        signed = self.package()
        def verify_file(raw):
            path.write_bytes(raw)
            output = io.StringIO()
            with contextlib.redirect_stdout(output), patch.object(sys, "argv", ["mini_cli", "verify", str(path)]):
                mini_cli.main()
            return output.getvalue()

        with self.assertRaisesRegex(Invalid, "Untrusted package"):
            verify_file(signed)
        with patch.object(mini_cli, "PUBLISHER", self.key.public_key().public_bytes_raw()):
            output = verify_file(signed)
            self.assertIn("Verified by Wollie", output)
            self.assertIn(digest(signed), output)
            with self.assertRaisesRegex(Invalid, "UNVERIFIED"):
                verify_file(pack(self.root))
            for bad in (signed.replace(b"Test", b"Altered"), signed.replace(b"1.0.0", b"1.0.1"),
                        json.dumps({**json.loads(signed), "signature": None}).encode()):
                with self.assertRaisesRegex(Invalid, "Untrusted package"):
                    verify_file(bad)
            with self.assertRaises(Invalid):
                verify_file(b" " * 32769)

    def test_quickstart_uses_a_supported_read_and_renders_fixture_data(self):
        guide = (Path(__file__).parent / "MINI_LAB.md").read_text(encoding="utf-8")
        for name in ("manifest.json", "backend.js", "index.html", "fixtures.json"):
            pattern = r"\*\*" + re.escape(name) + r"\*\*[^\n]*\n\n```\w+\n(.*?)\n```"
            sample = re.search(pattern, guide, re.S)
            self.assertIsNotNone(sample, name)
            (self.root / name).write_text(sample.group(1), encoding="utf-8")
        app = verify(pack(self.root), None)["manifest"]
        self.assertEqual(app["reads"], {"items": {"collection": "projects"}})
        output = self.root / "preview.html"
        with contextlib.redirect_stdout(io.StringIO()):
            mini_cli.preview(self.root, output)
        self.assertIn("Example project", output.read_text(encoding="utf-8"))

    def test_unsigned_exact_consent_and_revocation_during_read(self):
        signed = self.package()
        raw = pack(self.root)
        with self.assertRaises(Invalid):
            verify(signed, None)
        with self.assertRaises(Invalid):
            verify(raw, self.key.public_key())
        active = [True]
        def scoped(scope, ref, name, body):
            self.assertEqual(scope, (self.who, digest(raw)))
            self.assertEqual((ref, name, body), ("personal", "list", {}))
            active[0] = False
            return {"ok": True}
        host = Installation("demo", None, self.who, allow=self.config["reads"],
                            connections={"personal":{"name":"Personal","context":{}}},
                            transport=scoped, active=lambda _:active[0])
        with self.assertRaises(Invalid):
            host.activate(raw, approved_digest=digest(raw))
        host.activate(raw, approved_digest=digest(raw), accept_unverified=True)
        client = host.bind(self.who)
        with self.assertRaises(Invalid):
            client.read("list", connection="personal")
        self.assertFalse(active[0])
        with self.assertRaises(Invalid):
            host.bind(self.who)

    def test_artifact_identity(self):
        original = self.package()
        with self.assertRaises(Invalid):
            verify(original, Ed25519PrivateKey.generate().public_key())
        with self.assertRaises(Invalid):
            self.install(original.replace(b"<p>Test", b"<p>Other"))
        with self.assertRaises(Invalid):
            self.host.activate(original, approved_digest="0"*64)
        self.install(original)
        with self.assertRaises(Invalid):
            self.install(self.package("return {};"))

    def test_scope_and_revocation(self):
        binding = self.install(self.package())
        for wrong in [("other","teacher"), ("house","guest")]:
            with self.assertRaises(Invalid):
                self.host.bind(wrong)
        for tool, args in [("list", {"connection":"absent"}), ("write",{"connection":"one"}),
                           ("list",{"connection":"one", "user":"admin"})]:
            with self.assertRaises(Invalid):
                binding.read(tool, **args)
        self.host.revoke()
        with self.assertRaises(Invalid):
            binding.read("list", connection="one")

    def test_new_route_requires_separate_host_permission(self):
        previous = self.install(self.package())
        self.config["version"] = "1.1.0"
        self.config["reads"]["more"] = {"url":"https://sample.invalid/change", "method":"POST"}
        with self.assertRaises(Invalid):
            self.install(self.package())
        self.assertEqual(previous.manifest["version"], "1.0.0")

    def test_unsupported_contract(self):
        self.config["contract"] = "mini/write"
        with self.assertRaises(Invalid):
            self.package()

    def test_runtime_accepts_only_exact_fixture_requests(self):
        self.assertEqual(self.install(self.package()).read("list", connection="one"), {"ok":True})
        self.config["version"] = "1.0.1"
        client = self.install(self.package("return api.read('list', {unexpected: true});"))
        with self.assertRaises(Invalid):
            client.read("list",connection="one")

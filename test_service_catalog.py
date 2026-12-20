"""Check versioned service apps using only this SDK and fictional data."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from wollie_sdk import mini, mini_cli
from wollie_sdk.service_catalog import check_service, load_catalog
from wollie_sdk.services import ServiceLab
from wollie_sdk.workflow import Invalid, canonical


class ServiceCatalogTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.app = self.root / "allocation"
        self.app.mkdir()
        for name in ("manifest.json", "index.html", "backend.js", "fixtures.json"):
            shutil.copyfile(Path(__file__).parent / "examples" / "allocation" / name, self.app / name)
        self.manifest = json.loads((self.app / "manifest.json").read_bytes())
        self.principal = ("demo", "guest")

    def cli(self, *args):
        with patch.object(sys, "argv", ["mini_cli", *map(str, args)]), contextlib.redirect_stdout(io.StringIO()):
            mini_cli.main()

    def pack(self, **fields):
        (self.app / "manifest.json").write_bytes(canonical({**self.manifest, **fields}))
        return mini.pack(self.app)

    def test_application_exercises_first_page_chat_and_bounded_proposal(self):
        package, preview = self.root / "app.wollie", self.root / "preview.html"
        with patch("socket.socket.connect", side_effect=AssertionError("Network call")), \
                patch("wollie_sdk.mini.execute", side_effect=AssertionError("Executed backend")):
            self.cli("check", self.app, "--client", 200, "--host", "0.7.13")
            self.cli("pack", self.app, "--out", package)
            self.cli("preview", self.app, "--out", preview)
            self.assertIn("Demo portfolio", preview.read_text())
            raw = package.read_bytes()
            self.assertNotIn(b"Demo portfolio", raw)
            self.assertEqual(self.manifest, mini.verify(raw, None)["manifest"])
            lab = ServiceLab("allocation", None, self.principal, mini.fixture_for(self.app))
            lab.activate(raw, approved_digest=mini.digest(raw), accept_unverified=True)
            session = lab.bind(self.principal)
            first = session.chat_read("personal", "allocation_snapshot")
            self.assertEqual(first["total"]["usd"], 10000)
            self.assertEqual(first["items"][0]["symbol"], "ETH")
            last = session.query("personal", "assets", {"cursor": first["next"]})
            self.assertIsNone(last["next"])
            receipt = session.propose_service("personal", "add_account", {"label": "Sample"})
            self.assertFalse(receipt["saved"])
            self.assertEqual(receipt["status"], "pending_confirmation")
            for ref, tool in (("other", "allocation_snapshot"), ("personal", "assets"), ("personal", "add_account")):
                with self.assertRaises(Invalid):
                    session.chat_read(ref, tool)
            lab.revoke()
            with self.assertRaises(Invalid):
                session.chat_read("personal", "allocation_snapshot")

    def test_requirements_and_summary_are_jointly_required(self):
        original = self.manifest
        for fields in ({"summary": ""}, {"summary": "x" * 241}, {"summary": "leading "},
                       {"summary": "hello\nworld"}, {"requires": None},
                       {"requires": {**original["requires"], "schema_max": 0}},
                       {"requires": {**original["requires"], "schema_min": 2}},
                       {"requires": {**original["requires"], "min_client": 1000000000}},
                       {"requires": {**original["requires"], "api": True}},
                       {"requires": {**original["requires"], "api": 1.0}},
                       {"requires": {**original["requires"], "min_host": "0.7.013"}},
                       {"requires": {**original["requires"], "owner": "self"}}):
            with self.subTest(fields=fields), self.assertRaises(Invalid):
                self.pack(**fields)
        for missing in ("requires", "summary"):
            self.manifest = {k: v for k, v in original.items() if k != missing}
            with self.assertRaises(Invalid):
                self.pack(tools={"x": {"description": "test", "inputs": []}})

    def test_empty_writes_and_opt_in_tools(self):
        raw = self.pack(writes=[], tools={"list": {"description": "Display list", "inputs": []}})
        check_service(mini.verify(raw, None)["manifest"])
        fixture = mini.fixture_for(self.app)
        fixture["allow"]["writes"] = []
        lab = ServiceLab("allocation", None, self.principal, fixture)
        lab.activate(raw, approved_digest=mini.digest(raw), accept_unverified=True)
        session = lab.bind(self.principal)
        self.assertEqual(session.actions("personal"), [])
        self.assertTrue(session.query("personal", "assets")["items"])
        with self.assertRaises(Invalid):
            session.propose_service("personal", "add_account", {"label": "Sample"})
        with self.assertRaises(Invalid):
            session.chat_read("personal", "list")
        for extra in ({"route": "add_account"}, {"route": "assets", "inputs": ["label"]},
                      {"route": "asset"}, {"route": ["assets"]}, {"route": "assets", "url": "https://example.org"}):
            with self.subTest(extra=extra), self.assertRaises(Invalid):
                self.pack(tools={"x": {"description": "test", "inputs": [], **extra}})
        self.manifest.pop("requires")
        self.manifest.pop("summary")
        with self.assertRaises(Invalid):
            self.pack()

    def test_target_compatibility_and_declared_capabilities(self):
        self.cli("check", self.app, "--host", "0.10.0", "--client", "201")
        for args in (("--host", "0.7.12"), ("--host", "0.7.13-beta"), ("--client", "199")):
            with self.subTest(args=args), self.assertRaises(Invalid):
                self.cli("check", self.app, *args)
        for fields in ({"api": 2}, {"schema_min": 2, "schema_max": 3},
                       {"min_client": 201}, {"min_host": "0.7.14"}):
            with self.subTest(fields=fields), self.assertRaises(Invalid):
                check_service({**self.manifest, "requires": {**self.manifest["requires"], **fields}},
                              client=200, host="0.7.13")
        for fields in ({"service": "missing"}, {"writes": ["unknown"]},
                       {"reads": {**self.manifest["reads"], "unknown": {"operation": "unknown"}}},
                       {"reads": {"account": {"operation": "account"}},
                        "tools": {"chat": {"description": "Read account", "route": "account", "inputs": []}}}):
            with self.subTest(fields=fields), self.assertRaises(Invalid):
                check_service({**self.manifest, **fields})

    def test_new_descriptor_can_be_checked_without_an_sdk_update(self):
        catalog = self.root / "snapshot.json"
        service = {**load_catalog()["portfolio"], "service": "sandbox"}
        catalog.write_bytes(canonical([service]))
        self.pack(service="sandbox")
        self.cli("check", self.app, "--catalog", catalog)
        for sample in ([service] * 2, [{**service, "schema": 0}], [{**service, "chat_reads": ["missing"]}],
                       [{**service, "label": "🚲" * 61}],
                       [{**service, "chat_reads": []}], [{**service, "writes": {}}],
                       [{**service, "writes": {"assets": "conflict"}}], [], {}):
            catalog.write_bytes(canonical(sample))
            with self.assertRaises(Invalid):
                self.cli("check", self.app, "--catalog", catalog)

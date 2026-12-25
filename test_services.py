"""Offline service examples, scoped access and contract separation."""
import base64
import contextlib
from copy import deepcopy
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from wollie_sdk import mini, mini_cli
from wollie_sdk.services import PROPOSAL_BYTES, ServiceLab
from wollie_sdk.workflow import Invalid, canonical


class ServiceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        guide = Path(__file__).with_name("SERVICES.md").read_text(encoding="utf-8")
        for name in ("manifest.json", "backend.js", "index.html", "fixtures.json"):
            pattern = r"\*\*" + re.escape(name) + r"\*\*\n\n```\w+\n(.*?)\n```"
            sample = re.search(pattern, guide, re.S)
            self.assertIsNotNone(sample, name)
            (self.root / name).write_text(sample.group(1), encoding="utf-8")
        self.fixture = mini.fixture_for(self.root)
        self.manifest = json.loads((self.root / "manifest.json").read_bytes())
        self.principal = ("house", "reader")
        self.key = Ed25519PrivateKey.generate()
        self.raw = mini.pack(self.root, self.key)

    def pack(self, **fields):
        (self.root / "manifest.json").write_bytes(canonical({**self.manifest, **fields}))
        return mini.pack(self.root, self.key)

    def host(self, fixture=None):
        return ServiceLab("reading_room", self.key.public_key(), self.principal, fixture or self.fixture)

    def bind(self, host, raw=None):
        raw = raw or self.raw
        host.activate(raw, approved_digest=mini.digest(raw))
        return host.bind(self.principal)

    def cli(self, *args):
        with patch.object(sys, "argv", ["mini_cli", *map(str, args)]), contextlib.redirect_stdout(io.StringIO()) as out:
            mini_cli.main()
            return out.getvalue()

    def test_examples_are_offline_and_scoped(self):
        host = self.host()
        session = self.bind(host)
        with patch("socket.socket.connect", side_effect=AssertionError("Network call")):
            for connection, title in (("north", "North atlas"), ("south", "South atlas")):
                books = session.query(connection, "books")
                self.assertEqual(books["items"], [{"id": "42", "title": title}])
                books["items"].clear()
                self.assertTrue(session.query(connection, "books")["items"])
            self.assertEqual(session.propose_service("north", "reserve", {"book": "42"}),
                             {"status": "pending_confirmation", "operation": "reserve", "saved": False})
            self.assertEqual(session.query("north", "books")["items"][0]["id"], "42")
            self.assertFalse(hasattr(session, "confirm"))
            self.assertFalse(hasattr(session, "execute"))
            self.assertEqual(session.actions("north"), ["reserve"])
            self.assertEqual(session.actions("south"), [])
            session.actions("south").append("reserve")
            self.fixture["connections"]["south"]["context"]["writes"].append("reserve")
            with self.assertRaises(Invalid):
                session.propose_service("south", "reserve", {"book": "42"})

    def test_settings_offer_is_one_way(self):
        host = self.host()
        session = self.bind(host)
        self.assertEqual(session.request_settings("south"), {"status": "shortcut_requested"})
        for connection, section in (("elsewhere", "accounts"), ("north", "https://example.org"),
                                    ("north", {"value": "forbidden"})):
            with self.assertRaises(Invalid):
                session.request_settings(connection, section)
        host.revoke()
        with self.assertRaises(Invalid):
            session.request_settings("south")

    def test_distinct_signature_domain(self):
        envelope = json.loads(self.raw)
        payload = envelope["payload"]
        self.assertEqual(mini.verify(self.raw, self.key.public_key()), payload)
        self.key.public_key().verify(base64.b64decode(envelope["signature"]),
                                     b"Wollie mini service v1\0" + canonical(payload))
        for domain in (mini.DOMAIN, mini.RECORD_DOMAIN):
            envelope["signature"] = base64.b64encode(self.key.sign(domain + canonical(payload))).decode()
            with self.assertRaises(Invalid):
                mini.verify(canonical(envelope), self.key.public_key())
        with self.assertRaises(Invalid):
            mini.verify(self.raw.replace(b"library", b"school"), self.key.public_key())
        with self.assertRaises(Invalid):
            mini.verify(self.raw, None)

    def test_unsigned_service_needs_review_of_the_exact_package(self):
        host = ServiceLab("reading_room", None, self.principal, self.fixture)
        raw = mini.pack(self.root)
        with self.assertRaises(Invalid):
            host.activate(raw, approved_digest=mini.digest(raw))
        with self.assertRaises(Invalid):
            host.activate(raw, approved_digest="0"*64, accept_unverified=True)
        host.activate(raw, approved_digest=mini.digest(raw), accept_unverified=True)
        self.assertEqual(host.bind(self.principal).actions("north"), ["reserve"])

    def test_rejects_mixed_contracts_and_invalid_operations(self):
        for fields in ({"service": ""}, {"service": "other/id"}, {"service": "invalid_"},
                       {"contract": mini.CONTRACT}, {"contract": mini.RECORDS}, {"model": {}},
                       {"reads": {}}, {"reads": {"books": {"operation": "other"}}},
                       {"reads": {"books": {"operation": "books", "method": "POST"}}},
                       {"reads": {"books": {"collection": "reminders"}}},
                       {"reads": {f"op{i}": {"operation": f"op{i}"} for i in range(25)}},
                       {"writes": ["reserve", "reserve"]}, {"writes": []}, {"writes": ["books"]},
                       {"writes": ["a__b"]}, {"writes": [[]]}, {"writes": ["A"]},
                       {"writes": [f"write{i}" for i in range(17)]}, {"tools": {}}):
            with self.subTest(fields=fields), self.assertRaises(Invalid):
                self.pack(**fields)
        raw = self.pack(reads={f"op{i}": {"operation": f"op{i}"} for i in range(24)},
                        writes=[f"write{i}" for i in range(16)])
        mini.verify(raw, self.key.public_key())

    def test_policy_change_needs_new_host_grant(self):
        host = self.host()
        session = self.bind(host)
        for fields in ({"writes": ["reserve", "return"]}, {"service": "archive"},
                       {"reads": {"authors": {"operation": "authors"}}}):
            with self.subTest(fields=fields), self.assertRaises(Invalid):
                self.bind(host, self.pack(version="0.2.0", **fields))
        self.assertTrue(session.query("north", "books"))
        self.bind(host, self.pack(version="0.2.0"))
        with self.assertRaises(Invalid):
            session.propose_service("north", "reserve", {"book": "42"})

    def test_unknown_connections_and_revoked_session(self):
        host = self.host()
        session = self.bind(host)
        for principal in (("house", "guest"), ("other", "reader")):
            with self.assertRaises(Invalid):
                host.bind(principal)
        for request in (session.query, session.propose_service):
            for connection in ("missing", [], None):
                with self.assertRaises(Invalid):
                    request(connection, "books" if request == session.query else "reserve", {})
        with self.assertRaises(Invalid):
            session.query("north", "reserve")
        with self.assertRaises(Invalid):
            session.propose_service("north", "books", {})
        with self.assertRaises(Invalid):
            session.query("north", "books", {"typo": 1})
        host.revoke()
        with self.assertRaises(Invalid):
            session.actions("north")
        with self.assertRaises(Invalid):
            session.query("north", "books")
        with self.assertRaises(Invalid):
            session.propose_service("north", "reserve", {})

    def test_proposals_cannot_carry_authority(self):
        session = self.bind(self.host())
        for data in ({"approve": True}, {"options": [{"user_id": 7}]}, {"connection_id": "south"},
                     {"token": "secret"}, {"grant": True}, {"confirmed": True},
                     {"data": "\N{EURO SIGN}" * (PROPOSAL_BYTES // 2)}, [], None, {"number": float("inf")}):
            with self.subTest(keys=list(data) if isinstance(data, dict) else None), self.assertRaises(Invalid):
                session.propose_service("north", "reserve", data)

    def test_exact_fixtures(self):
        for extra in ({"writes": ["other"]}, {"date": "2030-02-29"}, {"owner": "teacher"}):
            fixture = deepcopy(self.fixture)
            fixture["connections"]["north"]["context"].update(extra)
            with self.assertRaises(Invalid):
                self.host(fixture)
        fixture = deepcopy(self.fixture)
        fixture["connections"]["north"]["replies"] *= 2
        with self.assertRaises(Invalid):
            self.host(fixture)
        self.fixture["connections"]["north"]["context"]["date"] = "2030-03-01"
        self.assertEqual(self.bind(self.host()).connections[0]["date"], "2030-03-01")
        self.fixture["examples"][0]["body"] = {"unknown": 1}
        with self.assertRaises(Invalid):
            self.host()

    def test_cli_and_sandboxed_browser_preview(self):
        package = self.root / "app.wollie"
        output = self.root / "preview.html"
        self.assertIn("unverified", self.cli("check", self.root))
        self.cli("pack", self.root, "--out", package)
        self.assertEqual(package.read_bytes(), mini.pack(self.root))
        with self.assertRaisesRegex(Invalid, "UNVERIFIED"):
            self.cli("verify", package)
        package.write_bytes(self.raw)
        with patch.object(mini_cli, "PUBLISHER", self.key.public_key().public_bytes_raw()):
            self.assertIn("Verified by Wollie", self.cli("verify", package))
        self.fixture["connections"]["south"]["name"] = "</script><img src=x>"
        (self.root / "fixtures.json").write_bytes(canonical(self.fixture))
        (self.root / "index.html").write_text("<script>window.injected=true</script>")
        self.cli("preview", self.root, "--out", output)
        page = output.read_text(encoding="utf-8")
        self.assertIn('sandbox="allow-scripts"', page)
        self.assertIn("connect-src 'none'", page)
        self.assertIn("North atlas", page)
        self.assertIn("proposeService", page)
        self.assertIn("pending_confirmation", page)
        self.assertNotIn("<img src=x>", page)
        self.assertNotIn("<script>window.injected", page)
        self.assertNotIn("North atlas", package.read_text())

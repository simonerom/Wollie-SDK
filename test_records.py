"""Independent contract checks with a fictional, disposable owner."""
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import re
import tempfile
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from wollie_sdk import Invalid, mini
from wollie_sdk.mini_preview import preview
from wollie_sdk.records import RecordLab
from wollie_sdk.workflow import canonical


class RecordTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.app = {
            "id": "repairs", "contract": mini.RECORDS, "version": "0.1.0", "name": "Repairs",
            "model": {"summary": "Track repairs", "initial": "new",
                      "priorities": {"normal": "Normal", "high": "High"},
                      "states": {"new": {"label": "New", "closed": False, "next": ["done"]},
                                 "done": {"label": "Done", "closed": True, "next": []}}},
            "reads": json.loads(json.dumps(mini.RECORD_READS)),
            "tools": {"board": {"description": "Review repairs", "inputs": []}},
            "writes": ["create", "edit", "move", "comment"],
        }
        (self.root / "index.html").write_text("<p>Test</p>")
        (self.root / "backend.js").write_text("return api.read('records', {});")
        self.values = {"title": "Bicycle", "priority": "high"}
        self.now = 100

    def pack(self, key=None):
        (self.root / "manifest.json").write_bytes(canonical(self.app))
        return mini.pack(self.root, key)

    def lab(self, fixture=None):
        raw = self.pack()
        lab = RecordLab(raw, approved_digest=mini.digest(raw), accept_unverified=True,
                        fixture=fixture, clock=lambda: self.now)
        self.addCleanup(lab.close)
        return lab

    def test_artifact_and_domain_separation(self):
        key = Ed25519PrivateKey.generate()
        raw = self.pack(key)
        payload = mini.verify(raw, key.public_key())
        self.assertEqual(self.app, payload["manifest"])
        signature = base64.b64encode(key.sign(mini.DOMAIN + canonical(payload))).decode()
        with self.assertRaises(Invalid):
            mini.verify(canonical({"payload": payload, "signature": signature}), key.public_key())
        with self.assertRaises(Invalid):
            mini.verify(raw.replace(b"comment", b"delete"), key.public_key())
        with self.assertRaises(Invalid):
            RecordLab(self.pack(), approved_digest=mini.digest(self.pack()))
        with self.assertRaises(Invalid):
            RecordLab(raw, approved_digest="0"*64, author=key.public_key())
        (self.root / "index.html").write_text("!"*32768)
        with self.assertRaises(Invalid):
            self.pack(key)

    def test_records_cannot_request_other_stores_or_undeclared_writes(self):
        for field, value in [("writes", ["create","create"]), ("writes", ["post"]), ("writes", []),
                             ("writes", [{}]), ("model", {**self.app["model"], "repository": "a/b"}),
                             ("model", {**self.app["model"], "initial": "invalid"}),
                             ("reads", {"records": {"collection": "projects"}}),
                             ("reads", {**self.app["reads"],"web":{"url":"https://demo.com/a","method":"POST"}}),
                             ("contract", mini.CONTRACT)]:
            previous, self.app[field] = self.app[field], value
            with self.subTest(field=field, value=value), self.assertRaises(Invalid):
                self.pack()
            self.app[field] = previous
        self.app["writes"] = ["comment"]
        host = self.lab()
        with self.assertRaises(Invalid):
            host.prepare("create", self.values)
        with self.assertRaises(Invalid):
            host.read("records", {"owner": 1})
        with self.assertRaises(Invalid):
            host.read("delete", {})
        with self.assertRaises(Invalid):
            host.bind(("someone", "else"))

    def test_cancel_mutation_and_wrong_approver(self):
        host, other = self.lab(), self.lab()
        p = host.prepare("create", self.values)
        self.assertEqual([x["field"] for x in p["changes"]], ["title","details","due","priority","state"])
        self.assertEqual(p["changes"][3]["after"], "High (high)")
        self.assertEqual(host.read("records", {})["items"], [])
        with self.assertRaises(Invalid):
            other.confirm(p["token"], p["digest"])
        self.assertEqual(host.cancel(p["token"], p["digest"]), {"status":"cancelled"})
        with self.assertRaises(Invalid):
            host.confirm(p["token"], p["digest"])
        self.assertEqual(host.read("records", {})["items"], [])
        q = host.prepare("create", self.values)
        self.values["title"] = "Replaced"
        q["changes"][0]["after"] = "Replaced"
        with self.assertRaises(Invalid):
            host.confirm(q["token"], "0"*64)
        self.assertEqual(host.confirm(q["token"], q["digest"])["record"]["title"], "Bicycle")
        self.assertEqual(other.read("records", {})["items"], [])

    def test_expiry_revocation_and_double_confirmation(self):
        host = self.lab()
        p = host.prepare("create", self.values)
        self.assertEqual(p["expires"], self.now+600)
        self.now += 600
        with self.assertRaises(Invalid):
            host.confirm(p["token"], p["digest"])
        p = host.prepare("create", self.values)
        def confirm(_):
            try:
                return host.confirm(p["token"], p["digest"])["status"]
            except Invalid:
                return "denied"
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(confirm, range(2)), ["confirmed", "denied"])
        self.assertEqual(len(host.read("records", {})["items"]), 1)
        p = host.prepare("create", self.values)
        session = host.bind(host.principal)
        host.revoke()
        with self.assertRaises(Invalid):
            host.confirm(p["token"], p["digest"])
        with self.assertRaises(Invalid):
            host.read("records", {})
        with self.assertRaises(Invalid):
            session.manifest

    def test_stale_review_and_history(self):
        host = self.lab()
        def apply(p):
            return host.confirm(p["token"], p["digest"])["record"]
        item = apply(host.prepare("create", self.values))
        rid = item["id"]
        stale = host.prepare("move", {"state":"done"}, rid, 1)
        review = host.prepare("edit", {"due":"2031-02-02"}, rid, 1)
        self.assertEqual(review["changes"], [{"field":"due", "before":"", "after":"2031-02-02"}])
        self.assertEqual(host.read("detail", {"record":rid}), item)
        self.assertEqual(apply(review)["revision"], 2)
        with self.assertRaises(Invalid):
            apply(stale)
        for action, values in [("edit", self.values), ("edit", {"due":"2031-02-29"}),
                               ("move", {"state":"missing"}), ("edit", {"name":"bogus"}),
                               ("comment", {"text":" "}), ("comment", {"text":"A\u202EB"})]:
            with self.subTest(action=action, values=values), self.assertRaises(Invalid):
                host.prepare(action, values, rid, 2)
        apply(host.prepare("comment", {"text":"Fixed"}, rid, 2))
        done = apply(host.prepare("move", {"state":"done"}, rid, 3))
        self.assertEqual(done["revision"], 4)
        self.assertEqual(done["history"][1]["body"], "Fixed")
        self.assertEqual(host.read("records", {"open_only":True})["items"], [])

    def test_fixtures_and_scoped_reader(self):
        host = self.lab({"records":[{**self.values, "moves":["done"], "comments":["Ready"]}]})
        session = host.bind(host.principal)
        board = session.read("board", connection="personal")
        item, = board["items"]
        self.assertEqual(item["state"], "done")
        self.assertEqual(host.read("detail", {"record":item["id"]})["history"][0]["body"], "Ready")
        with self.assertRaises(Invalid):
            session.read("board", connection="other")

    def test_preview_keeps_untrusted_markup_outside_the_parent(self):
        self.pack()
        (self.root / "index.html").write_text("<script>window.pwned=1;</script>")
        fixture = {"records":[{**self.values,"title":"</script><img src=x>"}]}
        (self.root / "fixtures.json").write_bytes(canonical(fixture))
        out = self.root / "sample.html"
        with redirect_stdout(io.StringIO()):
            preview(self.root, out)
        page = out.read_text()
        self.assertIn('sandbox="allow-scripts"', page)
        self.assertIn('id="review"', page)
        self.assertIn('event.isTrusted', page)
        self.assertNotIn("<script>window.pwned", page)
        self.assertNotIn("<img src=x>", page)

    def test_records_guide_example(self):
        guide = (Path(__file__).parent / "RECORDS.md").read_text(encoding="utf-8")
        for name in ("manifest.json", "backend.js", "index.html"):
            pattern = r"\*\*" + re.escape(name) + r"\*\*\n\n```\w+\n(.*?)\n```"
            sample = re.search(pattern, guide, re.S)
            self.assertIsNotNone(sample, name)
            (self.root / name).write_text(sample.group(1), encoding="utf-8")
        raw = mini.pack(self.root)
        host = RecordLab(raw, approved_digest=mini.digest(raw), accept_unverified=True)
        self.addCleanup(host.close)
        preview_file = self.root / "example.html"
        with redirect_stdout(io.StringIO()):
            preview(self.root, preview_file)
        self.assertIn("Finish", preview_file.read_text())
        p = host.prepare("create", {"title":"Replace a tire", "priority":"normal"})
        item = host.confirm(p["token"], p["digest"])["record"]
        session = host.bind(host.principal)
        self.assertEqual(len(session.read("repairs", connection="personal")["items"]), 1)
        p = host.prepare("move", {"state":"done"}, item["id"], item["revision"])
        host.confirm(p["token"], p["digest"])
        self.assertEqual(session.read("repairs", connection="personal")["items"], [])

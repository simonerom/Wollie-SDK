import sqlite3
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from wollie_sdk import workflow as w


def example():
    return dict(contract="workflow/v1", id="issue", name="Issue", version="1.0.0",
                summary="Track issues", repository="author/issues", permissions=["records.private"],
                initial="new", priorities={"standard":"Standard"},
                states={"new":{"label":"New","closed":False,"next":["done"]},
                        "done":{"label":"Done","closed":True,"next":[]}})


class Tests(unittest.TestCase):
    def test_signature_and_origin(self):
        app = example()
        key = Ed25519PrivateKey.generate()
        raw = w.canonical({"app":app, "signature":key.sign(w.DOMAIN+w.canonical(app)).hex()})
        with self.assertRaises(w.Invalid):
            w.inspect_package(raw)
        with patch.object(w, "PUBLISHER", key.public_key().public_bytes_raw()):
            self.assertTrue(w.inspect_package(raw)[1])
            for bad in (raw.replace(b"Issue",b"Entry"), raw.replace(b"1.0.0",b"1.1.0")):
                with self.assertRaises(w.Invalid):
                    w.inspect_package(bad)
            with self.assertRaises(w.Invalid):
                w.inspect_package(raw, repository="other/issues")
        self.assertFalse(w.inspect_package(w.canonical({"app":app}))[1])

    def test_reject_unsafe_fields(self):
        for fields in ({"verified":True}, {"script":"run"}, {"permissions":["mail"]},
                       {"version":"../1"}, {"initial":"done"}, {"repository":"https://example.org"}):
            with self.assertRaises(w.Invalid):
                w.validate({**example(),**fields})
        for raw in (b'{"app":true,"app":false}', b'{}'*20000):
            with self.assertRaises(w.Invalid):
                w.decode(raw)

    def test_ownership_and_stale_changes(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript(w.DDL)
        flow = w.Workflow(example(), conn, 1)
        item = flow.change("create", {"title":"First", "priority":"standard"})
        for other in (w.Workflow(example(),conn,2), w.Workflow({**example(),"repository":"author/fork"},conn,1)):
            self.assertFalse(other.search()["items"])
            with self.assertRaises(w.Invalid):
                other.get(item["id"])
        flow.change("comment", {"text":"Reply"}, item["id"], 1)
        with self.assertRaises(w.Invalid):
            flow.change("move", {"state":"done"}, item["id"], 1)
        self.assertEqual(flow.get(item["id"])["revision"], 2)
        conn.close()

    def test_compare_additive_versions(self):
        from wollie_sdk.compatibility import compare, Incompatible
        old = example()
        new = example()
        old["version"], new["version"] = "1.9.0", "1.10.0"
        new["priorities"]["high"] = "High"
        self.assertEqual(compare(old, new)["priorities"], ["High"])
        with self.assertRaises(Incompatible):
            compare(new, old)
        new["priorities"].pop("standard")
        with self.assertRaises(Incompatible):
            compare(old, new)

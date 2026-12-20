import hashlib
from pathlib import Path
import tempfile
import unittest

from wollie_sdk.engine_check import inspect_service
from wollie_sdk.service_catalog import load_catalog
from wollie_sdk.workflow import Invalid, canonical


class ServiceBuild(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        descriptor = load_catalog()["argo"]
        contract = {k: v for k, v in descriptor.items() if k not in
                    {"service", "min_client", "min_host", "api", "fallback"}}
        self.release = dict(version="1.0.0", api=1, contract=dict(contract, name="argo"))
        for path, key in [("service.mjs", "sha256"), ("adapter.py", "adapter_sha256"),
                          ("policy.py", "policy_sha256")]:
            payload = b"raise RuntimeError('do not run')"
            (self.root / path).write_bytes(payload)
            self.release[key] = hashlib.sha256(payload).hexdigest()

    def inspect(self, **kw):
        (self.root / "release.json").write_bytes(canonical(self.release))
        return inspect_service(self.root, **kw)

    def test_build_and_independent_pins(self):
        name, pins = self.inspect()
        self.assertEqual(name, "argo")
        self.inspect(expected=pins)
        (self.root / "adapter.py").write_bytes(b"edited")
        with self.assertRaises(Invalid):
            self.inspect()
        self.release["adapter_sha256"] = hashlib.sha256(b"edited").hexdigest()
        with self.assertRaises(Invalid):
            self.inspect(expected=pins)

    def test_reject_undeclared_operations(self):
        self.release["contract"]["reads"]["extra"] = "Example"
        with self.assertRaises(Invalid):
            self.inspect()

    def test_reject_links(self):
        path = self.root / "policy.py"
        path.unlink()
        path.symlink_to(self.root / "adapter.py")
        with self.assertRaises(Invalid):
            self.inspect()

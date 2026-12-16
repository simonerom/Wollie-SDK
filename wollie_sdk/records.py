"""Disposable, single-installation development host for mini/records-v1."""
from __future__ import annotations

import secrets
import sqlite3
import time
from pathlib import Path
from threading import RLock

from .mini import Installation, RECORD_READS, RECORDS, digest, record_model, verify
from .workflow import DDL, MAX_PACKAGE, Workflow, canonical, decode, require


def record_fixture(source: Path):
    path = source / "fixtures.json"
    require(not path.is_symlink(), "Invalid fixture path")
    if not path.exists():
        return {"records": []}
    require(path.is_file() and path.stat().st_size <= MAX_PACKAGE, "Invalid record fixtures")
    return decode(path.read_bytes())


class RecordLab:
    """One local app, a fictional owner and an isolated SQLite database held in memory.

    Only the test host receives proposals and the ability to confirm. The backend
    receives a read channel via bind(). RecordLab is never exposed to app code.
    """

    def __init__(self, raw: bytes, *, approved_digest: str, accept_unverified=False,
                 principal=("sample", "preview"), author=None, fixture=None, clock=time.time):
        manifest = verify(raw, author)["manifest"]
        require(manifest["contract"] == RECORDS, "A records mini app is required")
        self.principal = principal
        self._active = True
        self._pending = {}
        self._lock = RLock()
        self._clock = clock
        self._writes = manifest["writes"]
        self._package = approved_digest
        self._installation = Installation(
            manifest["id"], author, principal, contract=RECORDS, allow=RECORD_READS,
            connections={"personal": {"name": "Personal", "context": {}}},
            transport=self._transport, active=lambda _: self._active,
        )
        self._installation.activate(raw, approved_digest=approved_digest, accept_unverified=accept_unverified)
        # Session dispatch may use a worker thread. Every DB operation takes the same lock.
        self._db = sqlite3.connect(":memory:", check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        try:
            self._db.executescript(DDL)
            self._flow = Workflow(record_model(manifest), self._db, 1)
            if fixture is not None:
                self._seed(fixture)
        except Exception:
            self.close()
            raise

    def close(self):
        with self._lock:
            self.revoke()
            self._db.close()

    def revoke(self):
        with self._lock:
            self._active = False
            self._installation.revoke()
            self._pending.clear()

    def bind(self, principal):
        return self._installation.bind(principal)

    def _transport(self, scope, connection, route, body):
        require(scope == (self.principal, self._package) and connection == "personal", "Invalid binding")
        return self.read(route, body)

    def _seed(self, fixture):
        seeds = decode(canonical(fixture))
        require(type(seeds) is dict and set(seeds) == {"records"} and type(seeds["records"]) is list
                and len(seeds["records"]) <= 100, "Invalid example records")
        for entry in seeds["records"]:
            require(type(entry) is dict, "Invalid sample record")
            moves = entry.pop("moves", [])
            comments = entry.pop("comments", [])
            require(type(moves) is list and type(comments) is list and len(moves) + len(comments) <= 64,
                    "Invalid sample history")
            item = self._flow.change("create", entry)
            for state in moves:
                item = self._flow.change("move", {"state": state}, item["id"], item["revision"])
            for text in comments:
                item = self._flow.change("comment", {"text": text}, item["id"], item["revision"])

    def read(self, route, body):
        with self._lock:
            require(self._active, "Grant expired")
            require(type(body) is dict and len(canonical(body)) <= 4096, "Invalid read")
            if route == "records":
                require(body.keys() <= {"offset", "state", "query", "open_only"}, "Invalid search")
                result = self._flow.search(**body)
                model = self._flow.app
                return {**result, "states": decode(canonical(model["states"])),
                        "priorities": dict(model["priorities"])}
            require(route == "detail" and "record" in body and body.keys() <= {"record", "offset"},
                    "Invalid detail request")
            return self._flow.get(**body)

    def _preview(self, intent):
        current = None if intent["action"] == "create" else self._flow.get(intent["record"])
        # Run the same validator and transition logic as confirmation. The outer
        # savepoint ensures neither a record nor a history entry is committed.
        self._db.execute("SAVEPOINT preview")
        try:
            after = self._flow.change(**intent)
        finally:
            self._db.execute("ROLLBACK TO preview")
            self._db.execute("RELEASE preview")
        if intent["action"] == "comment":
            changes = [{"field": "text", "before": None, "after": after["history"][0]["body"]}]
        else:
            changes = [{"field": key, "before": self._label(key, current[key]) if current else None,
                        "after": self._label(key, after[key])}
                       for key in ("title", "details", "due", "priority", "state")
                       if not current or current[key] != after[key]]
        require(changes, "No changes")
        return {"title": current["title"] if current else after["title"], "changes": changes}

    def _label(self, field, value):
        if field == "state":
            return f"{self._flow.app['states'][value]['label']} ({value})"
        if field == "priority":
            return f"{self._flow.app['priorities'][value]} ({value})"
        return value

    def _review(self, token, expires, intent):
        review = dict(token=token, expires=expires, action=intent["action"], record=intent["record"],
                      revision=intent["revision"], **self._preview(intent))
        fingerprint = digest(canonical([self._package, self.principal, review, intent]))
        return {**review, "digest": fingerprint}

    def prepare(self, action, values, record=None, revision=None):
        """Generate a host review. No record or history changes until confirm()."""
        with self._lock:
            require(self._active and action in self._writes, "Change not authorized")
            require(type(values) is dict and all(type(k) is str and type(v) is str for k, v in values.items()),
                    "Invalid fields")
            if action == "create":
                require(record is None and revision is None, "Unexpected ID")
            else:
                require(type(record) is str and type(revision) is int and revision > 0, "Invalid target")
            encoded = canonical(dict(action=action, values=values, record=record, revision=revision))
            require(len(encoded) <= 4096, "Oversized change")
            intent = decode(encoded)
            now = int(self._clock())
            self._pending = {k: v for k, v in self._pending.items() if v[0] > now}
            require(len(self._pending) < 32, "Too many pending changes")
            token = secrets.token_hex(24)
            review = self._review(token, now + 600, intent)
            self._pending[token] = (review["expires"], review["digest"], encoded)
            return review

    def _take(self, token, fingerprint):
        require(self._active and type(token) is str and type(fingerprint) is str,
                "Invalid or expired review")
        entry = self._pending.get(token)
        require(entry is not None and entry[1] == fingerprint, "Invalid or expired review")
        del self._pending[token]
        require(entry[0] > self._clock(), "Review expired")
        return entry[0], decode(entry[2])

    def confirm(self, token, fingerprint):
        with self._lock:
            expires, intent = self._take(token, fingerprint)
            check = self._review(token, expires, intent)
            require(check["digest"] == fingerprint and self._clock() < expires, "Review changed or expired")
            return {"status": "confirmed", "record": self._flow.change(**intent)}

    def cancel(self, token, fingerprint):
        with self._lock:
            self._take(token, fingerprint)
            return {"status": "cancelled"}

"""Public workflow/v1 contract. Only the trusted host runs this interpreter."""
from datetime import date, datetime, timezone
import hashlib
import json
import re
import unicodedata
from uuid import uuid4

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PUBLISHER = bytes.fromhex("6499c4b88aec01fd9d088ece2407459f55d55402f2f5d360fc9ac99051cdfde6")
DOMAIN = b"wollie/app/workflow/v1\0"
MAX_PACKAGE = 32768
VERSION = r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}"
IDENT = r"[a-z][a-z0-9_]{0,19}"
REPO = r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9][A-Za-z0-9_.-]{0,79}"
REVOKED = frozenset()  # Release digests withdrawn by the host publisher.


class Invalid(ValueError):
    """Invalid app or input, including a stale revision."""


def require(condition, reason):
    if not condition:
        raise Invalid(reason)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode()


def _unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON field")
    return result


def decode(raw):
    require(isinstance(raw, bytes) and len(raw) <= MAX_PACKAGE, "Invalid package size")
    try:
        return json.loads(raw.decode("utf8"), object_pairs_hook=_unique,
                          parse_constant=lambda _: require(False, "Invalid JSON"))
    except (ValueError, RecursionError) as exc:
        raise Invalid("Invalid JSON") from exc


def _keys(obj, fields):
    require(type(obj) is dict and set(obj) == set(fields.split()), "Unexpected or missing fields")


def _text(value, limit, required=True):
    require(type(value) is str and len(value) <= limit and (not required or value.strip())
            and all(c == "\n" or unicodedata.category(c) not in {"Cc", "Cf", "Cs"} for c in value),
            "Invalid or oversized text")
    return value.strip()


def validate(app):
    _keys(app, "contract id version repository name summary permissions initial states priorities")
    require(app["contract"] == "workflow/v1" and app["permissions"] == ["records.private"],
            "Unsupported contract or permissions")
    for field, regex in (("id", IDENT), ("repository", REPO), ("version", VERSION)):
        require(isinstance(app[field], str) and re.fullmatch(regex, app[field]), "Invalid " + field)
    _text(app["name"], 40)
    _text(app["summary"], 240)
    states, priorities = app["states"], app["priorities"]
    for options in (states, priorities):
        require(type(options) is dict and 1 <= len(options) <= 10
                and all(re.fullmatch(IDENT, k) for k in options), "Invalid choices")
    require(len(states) >= 2 and isinstance(app["initial"], str) and app["initial"] in states,
            "Missing initial state")
    for label in priorities.values():
        _text(label, 30)
    for name, state in states.items():
        _keys(state, "label closed next")
        _text(state["label"], 30)
        dest = state["next"]
        require(type(state["closed"]) is bool and type(dest) is list
                and all(isinstance(k, str) and k != name and k in states for k in dest)
                and len(set(dest)) == len(dest), "Invalid state transition")
    seen = {app["initial"]}
    for _ in states:
        seen.update(target for k in tuple(seen) for target in states[k]["next"])
    require(seen == states.keys() and not states[app["initial"]]["closed"]
            and any(s["closed"] for s in states.values()), "Unreachable or missing states")
    require(len(canonical(app)) <= MAX_PACKAGE - 512, "Oversized manifest")
    return app


def verify(raw, *, repository=None, version=None):
    """Trust comes only from the publisher key pinned in the installed runtime."""
    envelope = decode(raw)
    _keys(envelope, "app signature")
    app = validate(envelope["app"])
    data = canonical(app)
    try:
        signature = bytes.fromhex(envelope["signature"])
        Ed25519PublicKey.from_public_bytes(PUBLISHER).verify(signature, DOMAIN + data)
    except (TypeError, ValueError, InvalidSignature) as exc:
        raise Invalid("Not verified by Wollie") from exc
    require(hashlib.sha256(data).hexdigest() not in REVOKED, "Release withdrawn")
    require(repository is None or app["repository"] == repository, "Wrong repository")
    require(version is None or app["version"] == version, "Wrong version")
    return app


DDL = """
CREATE TABLE IF NOT EXISTS workflow_v1_records (
    namespace TEXT NOT NULL, owner INTEGER NOT NULL, id TEXT NOT NULL,
    title TEXT NOT NULL, details TEXT NOT NULL, priority TEXT NOT NULL,
    due TEXT NOT NULL, state TEXT NOT NULL, revision INTEGER NOT NULL, updated TEXT NOT NULL,
    PRIMARY KEY (namespace,owner,id)
);
CREATE TABLE IF NOT EXISTS workflow_v1_history (
    namespace TEXT NOT NULL, owner INTEGER NOT NULL, record TEXT NOT NULL,
    revision INTEGER NOT NULL, happened TEXT NOT NULL, kind TEXT NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY (namespace,owner,record,revision)
);
"""


class Workflow:
    """The host binds one SQLite connection and one authenticated owner per invocation."""

    def __init__(self, app, conn, owner):
        self.app = validate(app)
        require(type(owner) is int and owner > 0, "Owner required")
        self.conn = conn
        self.scope = (app["repository"] + "/" + app["id"], owner)

    def get(self, record, offset=0):
        require(isinstance(record, str) and re.fullmatch("[a-f0-9]{32}", record), "Invalid ID")
        require(type(offset) is int and 0 <= offset <= 1000000, "Invalid offset")
        row = self.conn.execute(
            "SELECT id,title,details,priority,due,state,revision,updated FROM workflow_v1_records "
            "WHERE namespace=? AND owner=? AND id=?", (*self.scope, record)).fetchone()
        require(row is not None, "Record unavailable")
        result = dict(row)
        events = self.conn.execute(
            "SELECT revision,happened,kind,body FROM workflow_v1_history WHERE namespace=? "
            "AND owner=? AND record=? ORDER BY revision DESC LIMIT 21 OFFSET ?",
            (*self.scope, record, offset)).fetchall()
        result["history"] = [dict(e) for e in events[:20]]
        result["more"] = len(events) > 20
        result["next"] = self.app["states"][result["state"]]["next"]
        return result

    def search(self, state="", query="", offset=0, open_only=False):
        require(type(offset) is int and 0 <= offset <= 1000000 and type(open_only) is bool,
                "Invalid search")
        require(isinstance(state, str) and (not state or state in self.app["states"]), "Unknown state")
        allowed = [k for k, s in self.app["states"].items()
                   if (not state or k == state) and not (open_only and s["closed"])]
        if not allowed:
            return {"items": [], "more": False}
        query = _text(query, 100, False)
        slots = ",".join("?" for _ in allowed)
        rows = self.conn.execute(
            "SELECT id,title,state,priority,due,revision FROM workflow_v1_records "
            f"WHERE namespace=? AND owner=? AND state IN ({slots}) "
            "AND instr(lower(title || ' ' || details),lower(?))>0 "
            "ORDER BY due='',due,updated DESC,id LIMIT 31 OFFSET ?",
            (*self.scope, *allowed, query, offset)).fetchall()
        return {"items": [dict(row) for row in rows[:30]], "more": len(rows) > 30}

    def change(self, action, values, record=None, revision=None):
        require(type(values) is dict, "Expected fields")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.conn.execute("SAVEPOINT workflow_change")
        try:
            if action == "create":
                require(record is None and revision is None, "Unexpected ID")
                record, revision = uuid4().hex, 0
                row = {"state": self.app["initial"]}
            else:
                row = self.get(record)
                require(type(revision) is int and revision == row["revision"], "Refresh the record first")
            if action in ("create", "edit"):
                require(values.keys() <= {"title", "details", "priority", "due"} and values,
                        "Unexpected or missing record fields")
                row.update(values)
                title = _text(row.get("title"), 120)
                details = _text(row.get("details", ""), 400, False)
                priority = row.get("priority")
                require(isinstance(priority, str) and priority in self.app["priorities"], "Invalid priority")
                due = _text(row.get("due", ""), 10, False)
                if due:
                    try:
                        require(date.fromisoformat(due).isoformat() == due, "Invalid date")
                    except ValueError as exc:
                        raise Invalid("Use YYYY-MM-DD") from exc
                body = title
                if action == "create":
                    self.conn.execute("INSERT INTO workflow_v1_records VALUES (?,?,?,?,?,?,?,?,?,?)",
                                      (*self.scope, record, title, details, priority, due, row["state"], 1, now))
                else:
                    self.conn.execute("UPDATE workflow_v1_records SET title=?,details=?,priority=?,due=? "
                                      "WHERE namespace=? AND owner=? AND id=?",
                                      (title, details, priority, due, *self.scope, record))
            elif action == "move":
                _keys(values, "state")
                state = values["state"]
                require(state in row["next"], "Transition not allowed")
                body = row["state"] + " → " + state
                self.conn.execute("UPDATE workflow_v1_records SET state=? WHERE namespace=? AND owner=? AND id=?",
                                  (state, *self.scope, record))
            elif action == "comment":
                _keys(values, "text")
                body = _text(values["text"], 400)
            else:
                raise Invalid("Unknown action")
            if revision:
                self.conn.execute("UPDATE workflow_v1_records SET revision=revision+1,updated=? "
                                  "WHERE namespace=? AND owner=? AND id=?", (now, *self.scope, record))
            self.conn.execute("INSERT INTO workflow_v1_history VALUES (?,?,?,?,?,?,?)",
                              (*self.scope, record, revision + 1, now, action, body))
            result = self.get(record)
            self.conn.execute("RELEASE workflow_change")
            return result
        except BaseException:
            self.conn.execute("ROLLBACK TO workflow_change")
            self.conn.execute("RELEASE workflow_change")
            raise


def inspect_package(raw, *, repository=None, version=None):
    """Only absence of a signature represents a community build. Bad signatures fail closed."""
    envelope = decode(raw)
    if type(envelope) is dict and "signature" in envelope:
        return verify(raw, repository=repository, version=version), True
    _keys(envelope, "app")
    app = validate(envelope["app"])
    require(repository is None or app["repository"] == repository, "Wrong repository")
    require(version is None or app["version"] == version, "Wrong version")
    require(hashlib.sha256(canonical(app)).hexdigest() not in REVOKED, "Release withdrawn")
    return app, False

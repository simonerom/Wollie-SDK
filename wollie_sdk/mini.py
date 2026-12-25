"""Versioned mini app packages, scoped sessions and offline development fixtures."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
from pathlib import Path
import re
from typing import Callable
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .workflow import MAX_PACKAGE, Invalid, canonical, decode, require, validate
from .mini_runner import execute

CONTRACT = "mini/read-v1"
DOMAIN = b"Wollie mini read v1\0"
RECORDS = "mini/records-v1"
RECORD_DOMAIN = b"Wollie mini records v1\0"
CONNECTOR = "mini/connector-v1"
CONNECTOR_DOMAIN = b"Wollie mini connector v1\0"
DATA = "mini/data-v1"
DATA_DOMAIN = b"Wollie mini data v1\0"
SERVICE = "mini/service-v1"
SERVICE_DOMAIN = b"Wollie mini service v1\0"
RECORD_READS = {"records": {"collection": "records"}, "detail": {"collection": "history"}}
CHANGES = ("create", "edit", "move", "comment")
_ID = re.compile("[a-z][a-z0-9_]{0,20}")
_VERSION = re.compile(r"(?:0|[1-9]\d{0,4})(?:\.(?:0|[1-9]\d{0,4})){2}", re.ASCII)


def _identifier(value):
    return type(value) is str and "__" not in value and not value.endswith("_") and _ID.fullmatch(value)


def _keys(data, expected):
    require(type(data) is dict and set(data) == set(expected.split()), "Unexpected fields")


def _text(value, size):
    return type(value) is str and 0 < len(value) <= size and value.strip() == value and value.isprintable()


def record_model(manifest):
    """Translate a record declaration to the existing state machine interpreter."""
    model = manifest["model"]
    _keys(model, "summary initial states priorities")
    return validate({**model, "contract": "workflow/v1", "id": manifest["id"], "name": manifest["name"],
                     "version": manifest["version"], "repository": "local/mini", "permissions": ["records.private"]})


def _positive_number(value):
    return type(value) is int and 0 < value <= 999999999


def _requirements(value):
    _keys(value, "api min_client min_host schema_min schema_max")
    require(all(_positive_number(value[field]) for field in ("api", "min_client", "schema_min", "schema_max"))
            and _text(value["min_host"], 18) and _VERSION.fullmatch(value["min_host"])
            and value["schema_min"] <= value["schema_max"], "Invalid service requirements")


def _validate(manifest):
    require(type(manifest) is dict and manifest.get("contract") in (CONTRACT, RECORDS, SERVICE, DATA, CONNECTOR),
            "Unsupported package")
    contract = manifest["contract"]
    extra = {CONTRACT: "", RECORDS: " model writes", SERVICE: " service writes", DATA: " storage", CONNECTOR: " connector"}
    extended = contract == SERVICE and "requires" in manifest
    if extended:
        extra[SERVICE] += " requires summary"
    if "jobs" in manifest:
        extra[contract] += " jobs"
    if "chat" in manifest:
        extra[contract] += " chat"
    _keys(manifest, "contract id version name reads tools" + extra[contract])
    if extended:
        _requirements(manifest["requires"])
        require(_text(manifest["summary"], 240), "Invalid service summary")
    require(_identifier(manifest["id"])
            and _text(manifest["name"], 50) and _text(manifest["version"], 18)
            and _VERSION.fullmatch(manifest["version"]), "Unsupported package")
    reads, tools = manifest["reads"], manifest["tools"]
    require(type(reads) is dict and 0 < len(reads) <= (24 if contract == SERVICE else 12), "Invalid reads")
    if contract == SERVICE:
        require(_identifier(manifest["service"]), "Invalid service")
        writes = manifest["writes"]
        require(type(writes) is list and (0 if extended else 1) <= len(writes) <= 16
                and all(_identifier(v) and v not in reads for v in writes)
                and len(set(writes)) == len(writes), "Invalid service writes")
    if contract == CONNECTOR:
        from .connector_model import validate_connector
        try:
            validate_connector(manifest)
        except ValueError:
            raise Invalid("Invalid connector") from None
    if contract == DATA:
        from .data import validate_storage
        validate_storage(manifest)
    if contract == RECORDS:
        require(reads == RECORD_READS, "Only private record reads are allowed")
        writes = manifest["writes"]
        require(type(writes) is list and 0 < len(writes) <= len(CHANGES)
                and all(v in CHANGES for v in writes) and len(set(writes)) == len(writes), "Invalid writes")
        record_model(manifest)
    for name, spec in reads.items():
        require(_identifier(name) and type(spec) is dict, "Invalid route")
        if contract in (SERVICE, CONNECTOR):
            require(spec == {"operation": name}, "Invalid service read")
            continue
        if "collection" in spec:
            _keys(spec, "collection")
            require(_identifier(spec["collection"]), "Invalid collection")
            continue
        _keys(spec, "url method")
        url = spec["url"]
        require(_identifier(name) and _text(url, 240)
                and re.fullmatch(r"https://[a-z0-9.-]+/[a-zA-Z0-9/_-]+", url)
                and urlsplit(url).hostname and spec["method"] in ("GET", "POST"), "Invalid route")
    require(type(tools) is dict and 0 < len(tools) <= 8, "Invalid tools")
    for name, spec in tools.items():
        if extended and type(spec) is dict and "route" in spec:
            _keys(spec, "description inputs route")
            require(_identifier(spec["route"]) and spec["route"] in reads and spec["inputs"] == [],
                    "Chat requires a declared read with no inputs")
        else:
            _keys(spec, "description inputs")
        args = spec["inputs"]
        require(_identifier(name) and _text(spec["description"], 180) and type(args) is list
                and len(args) <= 6 and all(_identifier(k) and k != "connection" for k in args)
                and len(set(args)) == len(args), "Invalid tool")
    if "chat" in manifest:
        from . import chat_model
        try:
            chat_model.validate(manifest)
        except ValueError:
            raise Invalid("Invalid chat contract") from None
    if "jobs" in manifest:
        from . import job_model
        try:
            job_model.validate(manifest)
        except ValueError:
            raise Invalid("Invalid jobs contract") from None
    return {CONTRACT: DOMAIN, RECORDS: RECORD_DOMAIN, SERVICE: SERVICE_DOMAIN, DATA: DATA_DOMAIN, CONNECTOR: CONNECTOR_DOMAIN}[contract]


def _validate_fixture(fixture):
    _keys(fixture, "allow connections examples")
    require(type(fixture["examples"]) is list and 0 < len(fixture["examples"]) <= 32,
            "Expected one to 32 sample calls")
    require(type(fixture["connections"]) is dict and 0 < len(fixture["connections"]) <= 8
            and all(_identifier(c) for c in fixture["connections"]), "Invalid sample connections")
    for item in fixture["connections"].values():
        _keys(item, "name context replies")
        require(_text(item["name"], 80) and type(item["context"]) is dict and type(item["replies"]) is list,
                "Invalid sample binding")
    return fixture


def fixture_for(source: Path):
    """Use only the lab's bounded local examples, never a referenced external file."""
    path = source / "fixtures.json"
    require(not path.is_symlink() and path.is_file() and path.stat().st_size <= MAX_PACKAGE,
            "Missing or oversized local fixtures")
    return _validate_fixture(decode(path.read_bytes()))


def _validate_sources(payload):
    require(all(type(payload[k]) is str and payload[k].strip() for k in ("backend", "frontend")),
            "Missing application source")
    require("</script" not in payload["backend"].lower(), "Closing script tags are not supported in backend.js")


def pack(source: Path, author: Ed25519PrivateKey | None = None) -> bytes:
    """Pack three fixed files with an optional author signature. Never run a build hook."""
    def read(name):
        p = source / name
        require(not p.is_symlink() and p.is_file() and p.stat().st_size <= MAX_PACKAGE, "Invalid source")
        return p.read_bytes()
    manifest = decode(read("manifest.json"))
    domain = _validate(manifest)
    payload = {"manifest": manifest, "backend": read("backend.js").decode(),
               "frontend": read("index.html").decode()}
    _validate_sources(payload)
    envelope = {"payload": payload}
    if author is not None:
        envelope["signature"] = base64.b64encode(author.sign(domain + canonical(payload))).decode()
    raw = canonical(envelope)
    require(len(raw) <= MAX_PACKAGE, "Package size limit exceeded")
    return raw


def verify(raw: bytes, trusted_key: Ed25519PublicKey | None):
    envelope = decode(raw)
    _keys(envelope, "payload signature" if trusted_key is not None else "payload")
    payload = envelope["payload"]
    _keys(payload, "manifest backend frontend")
    domain = _validate(payload["manifest"])
    try:
        if trusted_key is not None:
            trusted_key.verify(base64.b64decode(envelope["signature"], validate=True), domain + canonical(payload))
    except (InvalidSignature, TypeError, ValueError):
        raise Invalid("Untrusted package") from None
    _validate_sources(payload)
    return payload


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class Installation:
    """Host inputs are never read from a package. Every connection belongs to this principal."""
    def __init__(self, app_id, author, principal, *, allow, connections, transport, active, contract=CONTRACT):
        require(type(principal) is tuple and len(principal) == 2 and all(principal), "Invalid identity")
        require(connections and all(_identifier(ref) for ref in connections), "Invalid connections")
        self._allow = decode(canonical(allow))
        self._connections = {ref: {k: decode(canonical(value[k])) for k in ("name", "context")}
                             for ref, value in connections.items()}
        self._transport, self._active = transport, active
        self._contract = contract
        self.app_id = app_id
        self.author = author
        self.principal = principal
        self._raw = None
        self._versions = {}
        self._epoch = 0

    def activate(self, raw: bytes, *, approved_digest: str, accept_unverified=False):
        require(self.author is not None or accept_unverified is True, "Confirm unverified publisher")
        require(digest(raw) == approved_digest, "Review this exact artifact first")
        manifest = verify(raw, self.author)["manifest"]
        require(manifest["contract"] == self._contract, "Wrong contract for this installation")
        require(manifest["id"] == self.app_id, "Wrong application")
        requested = ({key: manifest[key] for key in ("service", "reads", "writes")}
                     if self._contract == SERVICE else manifest["reads"])
        if self._contract == CONNECTOR:
            from .connector_model import pin
            requested = {"pin": pin(manifest["connector"]), "reads": manifest["reads"]}
        require(requested == self._allow, "Route outside host policy")
        if self._contract == DATA and self._raw is not None:
            from .data import check_upgrade
            check_upgrade(verify(self._raw, self.author)["manifest"], manifest)
        version = manifest["version"]
        require(self._versions.get(version, approved_digest) == approved_digest, "Version already bound")
        if self._versions:
            def parts(v):
                return tuple(map(int, v.split(".")))
            require(parts(version) >= max(map(parts, self._versions)), "Downgrade requires separate review")
        self._versions[version] = approved_digest
        self._raw = raw
        self._epoch += 1

    def revoke(self):
        self._epoch += 1
        self._raw = None

    def bind(self, principal: tuple[str, str]):
        require(principal == self.principal and self._raw is not None, "Not authorized")
        epoch = self._epoch
        data = verify(self._raw, self.author)
        scope = (principal, digest(self._raw))

        def check():
            require(epoch == self._epoch and principal == self.principal and self._raw is not None
                    and self._active(scope), "Grant expired")

        check()
        session = Session
        if self._contract == SERVICE:
            from .services import ServiceSession
            session = ServiceSession
        return session(check, data, self._connections,
                       lambda ref, route, body: self._transport(scope, ref, route, body))


class Lab(Installation):
    """The offline adapter never falls back to the network."""
    def __init__(self, app_id, author, principal, fixture, *, contract=CONTRACT):
        require(contract in (CONTRACT, DATA, CONNECTOR), "Expected a read, connector or data app")

        def replay(scope, ref, route, body):
            request = (self._allow["reads"] if contract == CONNECTOR else self._allow)[route]
            hits = [entry for entry in fixture["connections"][ref]["replies"]
                    if entry["request"] == request and canonical(entry["body"]) == canonical(body)]
            require(len(hits) == 1, "No unique approved read")
            return hits[0]["response"]

        super().__init__(app_id, author, principal, allow=fixture["allow"],
                         connections=fixture["connections"], transport=replay, active=lambda _: True,
                         contract=contract)


class Session:
    def __init__(self, check: Callable, data: dict, connections: dict, transport: Callable):
        self._transport = transport
        self._check = check
        self._data = data
        self._connections = connections

    @property
    def manifest(self):
        self._check()
        return json.loads(canonical(self._data["manifest"]))

    @property
    def frontend(self):
        self._check()
        return self._data["frontend"]

    @property
    def connections(self):
        self._check()
        return [{"id": k, "name": v["name"]} for k, v in self._connections.items()]

    async def call_tool(self, name, arguments):
        tools = self.manifest["tools"]
        require(type(name) is str and name in tools and type(arguments) is dict, "Undeclared tool")
        require(set(arguments) == {"connection", *tools[name]["inputs"]}
                and _identifier(arguments["connection"]), "Invalid arguments")
        ref = arguments["connection"]
        require(ref in self._connections, "Unknown connection")
        binding = self._connections[ref]
        params = {k: arguments[k] for k in tools[name]["inputs"]}

        typed = (self.manifest.get("chat", {}).get("tools", {}).get(name)
                 or self.manifest.get("jobs", {}).get("tools", {}).get(name))
        if typed:
            from . import chat_model
            try:
                chat_model.arguments(typed, params)
            except ValueError:
                raise Invalid("Invalid arguments") from None
        else:
            require(all(_text(v, 200) for v in params.values()), "Invalid arguments")

        def reply(route, body):
            self._check()
            routes = self._data["manifest"]["reads"]
            require(type(route) is str and route in routes, "Unknown route")
            require(type(body) is dict and len(canonical(body)) <= 4096, "Invalid request")
            if self._data["manifest"]["contract"] == CONNECTOR:
                from .connector_model import query, project
                spec = self._data["manifest"]["connector"]["routes"][route]
                query(spec, body)
                value = project(spec["result"], self._transport(ref, route, body))
            else:
                value = self._transport(ref, route, body)
            self._check()
            return value

        result = await execute(self._data["backend"], {"tool": name, "input": params,
                               "context": binding["context"]}, reply)
        self._check()
        require(type(result) is dict and len(canonical(result)) <= 32000, "Unexpected tool result")
        if typed:
            try:
                chat_model.result(typed, result)
            except ValueError:
                raise Invalid("Invalid chat result") from None
        return result

    def preview_check(self, connection, operation, inputs, schedule, *, now):
        """One synthetic read and the next occurrence. Never start a timer or send an alert."""
        from . import job_model

        spec = self.manifest.get("jobs", {}).get("tools", {}).get(operation)
        require(spec and type(inputs) is dict and "connection" not in inputs, "Unknown check or arguments")
        try:
            due = job_model.next_time(schedule, now)
        except ValueError:
            raise Invalid("Invalid schedule") from None
        require(due is not None, "Schedule is in the past")
        result = self.read(operation, connection=connection, **inputs)
        return {"next_at": due, "result": result}

    def preview_change(self, connection, operation, body):
        """Show the same field diff as the host. This method only reads a snapshot."""
        from . import change_model
        from .connector_model import project

        require(self.manifest["contract"] == CONNECTOR and _identifier(connection)
                and connection in self._connections, "Unknown connection")
        policy = self.manifest["connector"]
        try:
            spec = change_model.operation(policy, operation)
            body = decode(canonical(body))
            change_model.arguments(spec, body)
            response = self._transport(connection, spec["read"], {"group": body["group"]})
            self._check()
            snapshot = project(policy["routes"][spec["read"]]["result"], response)
            rows = change_model.review(spec, body, snapshot)
        except ValueError:
            raise Invalid("Invalid or stale change") from None
        return {"action": spec["action"], "operation": operation, "group": body["group"],
                "connection": connection, "destination": spec["url"], "rows": rows}

    def read(self, name, **args):
        return asyncio.run(self.call_tool(name, args))

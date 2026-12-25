"""Fixture-only service calls with per-connection grants and proposal receipts."""
from datetime import date

from .mini import Installation, SERVICE, Session, _identifier, _keys, _validate_fixture
from .workflow import Invalid, canonical, decode, require


QUERY_BYTES = 4096
PROPOSAL_BYTES = 28672
HOST_FIELDS = frozenset({
    "owner", "owner_id", "uid", "user_id", "connection", "connection_id", "connectionid", "grant",
    "auth", "authorization", "token", "access_token", "refresh_token", "confirmation_token", "approval_token",
    "approved", "approve", "confirm", "confirmed", "decision", "__proto__", "prototype", "constructor",
})
_EMPTY = object()


def _check_json(value, depth=0):
    require(depth <= 12, "Too deeply nested")
    if type(value) is dict:
        for key, child in value.items():
            require(type(key) is str and key.lower() not in HOST_FIELDS, "Host-owned field")
            _check_json(child, depth + 1)
    elif type(value) is list:
        for child in value:
            _check_json(child, depth + 1)
    else:
        require(type(value) in (str, bool, int, float, type(None)), "Expected a JSON value")


def _body(body, limit):
    require(type(body) is dict, "Expected a JSON object")
    _check_json(body)
    try:
        raw = canonical(body)
    except ValueError as exc:
        raise Invalid("Invalid JSON value") from exc
    require(len(raw) <= limit, "Request too large")
    return raw


class ServiceSession(Session):
    """The mini app may ask for review. There is no decision or execution API."""

    def chat_read(self, connection, tool):
        """Replay a declared host read without executing package JavaScript."""
        tools = self.manifest["tools"]
        require(_identifier(tool) and tool in tools and "route" in tools[tool], "Unknown chat read")
        return self.query(connection, tools[tool]["route"])

    @property
    def connections(self):
        items = super().connections
        for item in items:
            context = self._connections[item["id"]]["context"]
            if "date" in context:
                item["date"] = context["date"]
        return items

    def actions(self, connection):
        self._check()
        require(_identifier(connection) and connection in self._connections, "Unknown connection")
        declared = self._data["manifest"]["writes"]
        actions = self._connections[connection]["context"].get("writes", declared)
        require(type(actions) is list and all(op in declared for op in actions)
                and len(set(actions)) == len(actions), "Undeclared service grant")
        return list(actions)

    def query(self, connection, operation, body=_EMPTY):
        self._check()
        require(_identifier(connection) and connection in self._connections, "Unknown connection")
        require(_identifier(operation) and operation in self._data["manifest"]["reads"], "Undeclared read")
        request = decode(_body({} if body is _EMPTY else body, QUERY_BYTES))
        result = self._transport(connection, operation, request)
        self._check()
        require(len(canonical(result)) <= 65536, "Reply too large")
        return result

    def request_settings(self, connection, section="credentials"):
        """Request a native shortcut. Never accept or return credentials."""
        self._check()
        require(_identifier(connection) and connection in self._connections, "Unknown connection")
        require(type(section) is str and section in
                ("credentials", "accounts", "plans", "attachments", "recovery"), "Unknown section")
        return {"status": "shortcut_requested"}

    def propose_service(self, connection, operation, body):
        require(operation in self.actions(connection), "Service change unavailable")
        _body(body, PROPOSAL_BYTES)
        self._check()
        return {"status": "pending_confirmation", "saved": False, "operation": operation}


class ServiceLab(Installation):
    """An offline service simulator. Replay exact queries and leave all changes pending."""

    def __init__(self, app_id, author, principal, fixture):
        fixture = _validate_fixture(decode(canonical(fixture)))
        allow = fixture["allow"]
        _keys(allow, "service reads writes")
        routes, writes = allow["reads"], allow["writes"]
        require(type(routes) is dict and type(writes) is list, "Invalid service permissions")
        samples = {}
        for ref, binding in fixture["connections"].items():
            context = binding["context"]
            require(context.keys() <= {"date", "writes"}, "Unexpected fixture context")
            if "date" in context:
                try:
                    valid = date.fromisoformat(context["date"]).isoformat() == context["date"]
                except (ValueError, TypeError):
                    valid = False
                require(valid, "Invalid fixture date")
            actions = context.get("writes", writes)
            require(type(actions) is list and all(_identifier(op) and op in writes for op in actions)
                    and len(set(actions)) == len(actions), "Undeclared service grant")
            for row in binding["replies"]:
                _keys(row, "route body response")
                require(_identifier(row["route"]) and row["route"] in routes, "Unexpected service read")
                key = (ref, row["route"], _body(row["body"], QUERY_BYTES))
                require(key not in samples, "Ambiguous sample read")
                samples[key] = canonical(row["response"])

        for example in fixture["examples"]:
            _keys(example, "connection route body")
            require(_identifier(example["connection"]) and _identifier(example["route"])
                    and (example["connection"], example["route"], _body(example["body"], QUERY_BYTES))
                    in samples, "Missing sample read")

        def replay(scope, ref, route, body):
            key = (ref, route, _body(body, QUERY_BYTES))
            require(key in samples, "No approved sample read")
            return decode(samples[key])

        super().__init__(app_id, author, principal, allow=allow, connections=fixture["connections"],
                         transport=replay, active=lambda _: True, contract=SERVICE)

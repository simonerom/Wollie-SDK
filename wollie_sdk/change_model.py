"""Public changes/v1 contract. Only a trusted host can approve and send the resulting command."""
import json
import re

from .connector_model import _check, _fields, _name, _url, project

LIMIT = 2**53 - 1
SLUG = r"[a-zA-Z0-9_-]{1,100}"
RECEIPT = {"request_id": "text", "status": "text"}


def validate(policy, tools, resources, required):
    changes = policy["changes"]
    _fields(changes, "contract operations")
    _check(changes["contract"] == "changes/v1")
    ops = changes["operations"]
    routes = policy["routes"]
    _check(type(ops) is dict and 1 <= len(ops) <= 8 and
           not ops.keys() & (tools.keys() | routes.keys()))
    blocked = {policy["oauth"][k] for k in ("authorize", "token", "redirect")}
    blocked.update(route["url"] for route in routes.values())
    for name, spec in ops.items():
        _fields(spec, "url method scopes action read receipt visibility max_batch")
        _check(_name(name) and spec["method"] == "POST" and spec["action"] in ("create", "update", "delete"))
        _check(_url(spec["url"]) in resources and spec["url"] not in blocked)
        _check(_name(spec["read"]) and spec["read"] in routes and
               _name(spec["receipt"]) and spec["receipt"] in routes)
        read, receipt = routes[spec["read"]], routes[spec["receipt"]]
        _check(receipt["query"] == {"request_id": "slug"} and receipt["result"] == RECEIPT)
        _check(read["query"] == {"group": "slug"} and read["url"] != receipt["url"])
        result = read["result"]
        _fields(result, "group items")
        _check(result["group"] == "text" and type(result["items"]) is list and len(result["items"]) == 1)
        item = result["items"][0]
        _fields(item, "target recipient revision visibility fields")
        _check(item["revision"] == "integer" and item["target"] == item["recipient"] == item["visibility"] == "text")
        fields = item["fields"]
        _check(type(fields) is dict and 1 <= len(fields) <= 16 and
               all(_name(k) and k != "error" and v in ("integer", "number", "boolean", "text")
                   for k, v in fields.items()))
        levels, scopes = spec["visibility"], spec["scopes"]
        _check(type(levels) is list and 1 <= len(levels) <= 12 and all(_name(k) for k in levels)
               and len(set(levels)) == len(levels))
        _check(type(spec["max_batch"]) is int and 1 <= spec["max_batch"] <= 32)
        _check(type(scopes) is list and scopes and all(s in policy["oauth"]["scopes"] for s in scopes)
               and scopes == sorted(set(scopes)))
        required.update(scopes)


def operation(policy, name):
    """Derive the editable fields from the authoritative read shape."""
    ops = policy.get("changes", {}).get("operations", {})
    _check(type(name) is str and name in ops)
    spec = ops[name]
    return {**spec, "fields": policy["routes"][spec["read"]]["result"]["items"][0]["fields"]}


def _slug(value):
    _check(type(value) is str and re.fullmatch(SLUG, value))


def _validate_item(spec, row, *, existing=False):
    deleting = not existing and spec["action"] == "delete"
    _fields(row, "target recipient revision" + ("" if deleting else " visibility fields"))
    _slug(row["target"])
    _slug(row["recipient"])
    revision = row["revision"]
    _check(type(revision) is int and 0 <= revision <= LIMIT)
    _check((revision == 0) == (not existing and spec["action"] == "create"))
    if not deleting:
        _check(row["visibility"] in spec["visibility"])
        values = row["fields"]
        _check(project(spec["fields"], values) == values)
        for value in values.values():
            if type(value) is str:
                _check(len(value) <= 2000 and all(c.isprintable() or c == "\n" for c in value))


def arguments(spec, body):
    _fields(body, "group items")
    _slug(body["group"])
    rows = body["items"]
    _check(type(rows) is list and 1 <= len(rows) <= spec["max_batch"])
    for row in rows:
        _validate_item(spec, row)
    _check(len({row["target"] for row in rows}) == len(rows))
    _check(len(_bytes(body)) <= 15000)


def _bytes(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def review(spec, body, snapshot):
    """Never use the package's description or a model-supplied before image."""
    arguments(spec, body)
    _check(snapshot["group"] == body["group"])
    current = {}
    for row in snapshot["items"]:
        _validate_item(spec, row, existing=True)
        _check(row["target"] not in current)
        current[row["target"]] = row
    changes = []
    for row in body["items"]:
        old = current.get(row["target"])
        if spec["action"] == "create":
            _check(old is None)
        else:
            _check(old and old["recipient"] == row["recipient"] and old["revision"] == row["revision"])
        after = None if spec["action"] == "delete" else row
        _check(_bytes(old) != _bytes(after))
        changes.append({"before": old, "after": after})
    return changes


def verified(spec, body, changes, receipt, key, snapshot):
    """An acknowledgement or missing item alone cannot prove a committed write."""
    _check(receipt["request_id"] == key and snapshot["group"] == body["group"])
    if receipt["status"] == "rejected":
        _check(_bytes(review(spec, body, snapshot)) == _bytes(changes))
        return "rejected"
    _check(receipt["status"] == "applied")
    current = {}
    for row in snapshot["items"]:
        _validate_item(spec, row, existing=True)
        _check(row["target"] not in current)
        current[row["target"]] = row
    for row in body["items"]:
        actual = current.get(row["target"])
        if spec["action"] == "delete":
            _check(actual is None)
        else:
            _check(actual and actual["revision"] > row["revision"])
            _check(_bytes(actual) == _bytes({**row, "revision": actual["revision"]}))
    return "confirmed"


def schema(spec, connections):
    def obj(props):
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}

    slug = {"type": "string", "pattern": "^" + SLUG + "$"}
    fields = {k: ({"type": "string", "maxLength": 2000} if kind == "text" else {"type": kind})
              for k, kind in spec["fields"].items()}
    item = {"target": slug, "recipient": slug, "revision": {"type": "integer", "minimum": 0, "maximum": LIMIT}}
    if spec["action"] != "delete":
        item.update(visibility={"type": "string", "enum": spec["visibility"]}, fields=obj(fields))
    return obj({"connection": {"type": "string", "enum": sorted(connections)}, "group": slug,
                "items": {"type": "array", "minItems": 1, "maxItems": spec["max_batch"], "items": obj(item)}})

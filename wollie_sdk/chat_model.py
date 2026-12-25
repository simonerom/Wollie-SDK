"""The public chat/v1 schema and its strict, bounded JSON values."""
import math
import re

from .connector_model import project

TYPES = ("text", "integer", "number", "boolean")
LIMIT = 2**53 - 1
_RESERVED = {"error", "constructor", "prototype", "connection", "authorization", "password",
             "access_token", "refresh_token", "client_secret", "tool_calls", "tool_use"}


def _check(ok):
    if not ok:
        raise ValueError("Invalid chat contract or value")


def _key(value):
    return (type(value) is str and re.fullmatch("[a-z][a-z0-9_]{0,20}", value)
            and "__" not in value and not value.endswith("_") and value not in _RESERVED)


def _shape(spec, depth=0):
    _check(depth <= 5)
    if type(spec) is dict:
        _check(1 <= len(spec) <= 24 and all(_key(k) for k in spec))
        for sub in spec.values():
            _shape(sub, depth + 1)
    elif type(spec) is list:
        _check(len(spec) == 1)
        _shape(spec[0], depth + 1)
    else:
        _check(spec in TYPES)


def validate(manifest):
    chat = manifest["chat"]
    _check(manifest["contract"] in ("mini/data-v1", "mini/connector-v1")
           and type(chat) is dict and chat.keys() in ({"contract", "tools"}, {"contract", "tools", "proposals"})
           and chat["contract"] == "chat/v1")
    if "proposals" in chat:
        proposals = chat["proposals"]
        approved = manifest.get("connector", {}).get("changes", {}).get("operations", {})
        _check(type(proposals) is list and proposals and all(_key(k) and k in approved for k in proposals)
               and len(proposals) == len(set(proposals)))
    tools = chat["tools"]
    _check(type(tools) is dict and tools and tools.keys() <= manifest["tools"].keys())
    for name, tool in tools.items():
        _check(_key(name) and type(tool) is dict and tool.keys() == {"inputs", "result"})
        inputs = tool["inputs"]
        _check(type(inputs) is dict and inputs.keys() == set(manifest["tools"][name]["inputs"])
               and all(_key(k) and v in TYPES for k, v in inputs.items()))
        _check(type(tool["result"]) is dict)
        _shape(tool["result"])


def schema(spec, connections):
    fields = {"connection": {"type": "string", "enum": sorted(connections)}}
    for key, kind in sorted(spec["inputs"].items()):
        if kind == "text":
            fields[key] = {"type": "string", "minLength": 1, "maxLength": 200}
        elif kind == "boolean":
            fields[key] = {"type": "boolean"}
        else:
            fields[key] = {"type": kind, "minimum": -LIMIT, "maximum": LIMIT}
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def arguments(spec, values):
    _check(type(values) is dict and values.keys() == spec["inputs"].keys())
    for key, kind in spec["inputs"].items():
        value = values[key]
        _check((kind == "text" and type(value) is str and 0 < len(value) <= 200
                and value.isprintable() and value.strip() == value)
               or (kind == "boolean" and type(value) is bool)
               or (kind in ("integer", "number") and type(value) is int and abs(value) <= LIMIT)
               or (kind == "number" and type(value) is float and math.isfinite(value) and abs(value) <= LIMIT))


def result(spec, value):
    # The operation must return exactly the documented fields at every depth.
    _check(project(spec["result"], value) == value)

"""Static checks for mini/data-v1. The host independently validates every grant and value."""
from datetime import date
import math

from .workflow import canonical, require


def _default(kind, value):
    if kind == "text":
        return type(value) is str and len(value) <= 4096 and "\x00" not in value
    if kind == "boolean":
        return type(value) is bool
    if kind in {"integer", "number"}:
        return (type(value) is int or (kind == "number" and type(value) is float
                                       and math.isfinite(value))) and abs(value) < 2**53
    if kind == "date" and type(value) is str and len(value) == 10:
        try:
            return date.fromisoformat(value).isoformat() == value
        except ValueError:
            pass
    return False


def validate_storage(manifest):
    from .mini import _identifier, _keys

    storage = manifest["storage"]
    _keys(storage, "versions files")
    versions = storage["versions"]
    require(type(storage["files"]) is bool and type(versions) is list and 1 <= len(versions) <= 32,
            "Expected a file permission and one to 32 ordered schema steps")
    model = {}
    for step in versions:
        require(type(step) is dict and step, "Each schema step must add fields")
        for collection, fields in step.items():
            require(_identifier(collection) and collection not in ("files", "constructor", "prototype")
                    and type(fields) is dict and fields, "Invalid collection")
            extend = collection in model
            seen = model.setdefault(collection, set())
            for key, spec in fields.items():
                require(_identifier(key) and key not in ("constructor", "prototype")
                        and key not in seen, "Invalid or repeated field")
                _keys(spec, "type default" if extend else "type")
                require(spec["type"] in ("text", "integer", "number", "boolean", "date"), "Invalid type")
                if extend:
                    require(_default(spec["type"], spec["default"]), "Invalid migration default")
                seen.add(key)
            require(len(seen) <= 32, "Too many fields")
    expected = {key: {"collection": key} for key in model}
    if storage["files"]:
        expected["files"] = {"collection": "files"}
    require(manifest["reads"] == expected, "Declare one read per collection and enabled file store")


def check_upgrade(previous, candidate):
    """Check that the candidate preserves all previously published steps."""
    from .mini import DATA, _validate
    for app in (previous, candidate):
        _validate(app)
        require(app["contract"] == DATA, "Expected a data app")
    old, new = previous["storage"], candidate["storage"]
    prefix = new["versions"][:len(old["versions"])]
    require(previous["id"] == candidate["id"] and (not old["files"] or new["files"])
            and canonical(old["versions"]) == canonical(prefix), "Incompatible data upgrade")

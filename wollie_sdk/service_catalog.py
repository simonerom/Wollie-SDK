"""Offline contract checks against a portable snapshot of trusted service descriptions."""
from importlib.resources import files

from .mini import SERVICE, _VERSION, _identifier, _keys, _positive_number, _requirements, _text, _validate
from .workflow import MAX_PACKAGE, decode, require


def _version(value):
    require(_text(value, 18) and _VERSION.fullmatch(value), "Expected a numeric host version")
    return tuple(map(int, value.split(".")))


def _label(value, limit):
    # Native readers bound descriptor labels in UTF-16 code units.
    return _text(value, limit) and len(value.encode("utf-16-le")) <= limit * 2


def _descriptor(data):
    _keys(data, "api service resource label consent selection reads writes chat_reads min_client "
                "min_host schema schema_min schema_max fallback")
    _requirements({key: data[key] for key in ("api", "min_client", "min_host", "schema_min", "schema_max")})
    require(_identifier(data["service"]) and _identifier(data["resource"])
            and _label(data["label"], 120) and _label(data["consent"], 1000)
            and data["selection"] in ("single", "multiple") and data["fallback"] == "manage",
            "Invalid service descriptor")
    require(_positive_number(data["schema"]) and data["schema_min"] <= data["schema"] <= data["schema_max"],
            "Unsupported host schema")
    reads, writes, chat = data["reads"], data["writes"], data["chat_reads"]
    require(type(reads) is dict and reads and type(writes) is dict and not reads.keys() & writes.keys()
            and all(_identifier(key) and _label(label, 180) for key, label in (reads | writes).items()),
            "Invalid operation map")
    require(type(chat) is list and all(_identifier(key) and key in reads for key in chat)
            and len(set(chat)) == len(chat), "Invalid chat reads")
    return data


def load_catalog(path=None):
    """Read a fixed local snapshot. A developer override grants no permissions on a live host."""
    if path is None:
        path = files("wollie_sdk").joinpath("services.json")
    else:
        require(path.is_file() and not path.is_symlink(), "Expected a local catalog file")
    with path.open("rb") as file:
        entries = decode(file.read(MAX_PACKAGE + 1))
    require(type(entries) is list and entries, "Expected a non-empty service catalog")
    result = {}
    for entry in entries:
        name = _descriptor(entry)["service"]
        require(name not in result, "Duplicate service descriptor")
        result[name] = entry
    return result


def check_service(manifest, *, catalog=None, client=None, host=None):
    """Check an extended service manifest and optionally a specific client build and server release."""
    _validate(manifest)
    require(manifest["contract"] == SERVICE and "requires" in manifest, "Expected a versioned service manifest")
    descriptor = load_catalog(catalog).get(manifest["service"])
    require(descriptor, "Unknown service in this catalog")
    required = manifest["requires"]
    require(required["api"] == descriptor["api"], "Unsupported service API")
    require(required["schema_min"] <= descriptor["schema"] <= required["schema_max"],
            "Unsupported service schema")
    if client is not None:
        require(_positive_number(client) and client >= max(descriptor["min_client"], required["min_client"]),
                "Client update required")
    if host is not None:
        require(_version(host) >= max(_version(descriptor["min_host"]), _version(required["min_host"])),
                "Server update required")
    require(manifest["reads"].keys() <= descriptor["reads"].keys(), "Unsupported read")
    require(set(manifest["writes"]) <= descriptor["writes"].keys(), "Unsupported write")
    for spec in manifest["tools"].values():
        require("route" not in spec or spec["route"] in descriptor["chat_reads"], "Unsupported chat read")
    return descriptor

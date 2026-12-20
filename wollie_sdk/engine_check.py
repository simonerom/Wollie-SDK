"""Offline inspection for service authors. Never import or execute the inspected files."""
import argparse
import hashlib
from pathlib import Path

from .mini import _VERSION
from .service_catalog import load_catalog
from .workflow import Invalid, MAX_PACKAGE, decode, require


def _data(path, limit):
    require(path.is_file() and not path.is_symlink(), f"Expected a regular {path.name} file")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(0 < len(data) <= limit, f"Unexpected size for {path.name}")
    return data


def inspect_service(folder, *, catalog=None, expected=None):
    """Check service build consistency. An operator must supply independent pins for authenticity."""
    require(folder.is_dir() and not folder.is_symlink(), "Expected a service build directory")
    release = decode(_data(folder / "release.json", MAX_PACKAGE))
    require(type(release) is dict and set(release) == {
        "api", "version", "contract", "sha256", "policy_sha256", "adapter_sha256"
    }, "Invalid release metadata")
    version = release["version"]
    require(type(version) is str and _VERSION.fullmatch(version), "Invalid version")
    contract = release["contract"]
    require(type(contract) is dict and type(contract.get("name")) is str, "Invalid contract")
    descriptor = load_catalog(catalog).get(contract["name"])
    require(descriptor and type(release["api"]) is int and release["api"] == descriptor["api"],
            "Unsupported service")
    for field in ("resource", "selection", "label", "consent", "reads", "writes",
                  "schema", "schema_min", "schema_max"):
        require(type(contract.get(field)) is type(descriptor[field]) and contract[field] == descriptor[field],
                f"Service catalog mismatch for {field}")
    chat = contract.get("chat_reads")
    require(type(chat) is list and all(type(k) is str for k in chat)
            and sorted(chat) == sorted(descriptor["chat_reads"]), "Unexpected chat reads")
    pins = {"version": version}
    for path, key in (("service.mjs", "sha256"), ("policy.py", "policy_sha256"),
                      ("adapter.py", "adapter_sha256")):
        pins[key] = hashlib.sha256(_data(folder / path, 8 * 1024 * 1024)).hexdigest()
        require(release[key] == pins[key], f"Digest mismatch for {path}")
    if expected is not None:
        require(pins == expected, "Build differs from reviewed pins")
    return contract["name"], pins


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--catalog", type=Path)
    args = parser.parse_args()
    try:
        name, pins = inspect_service(args.folder, catalog=args.catalog)
    except (Invalid, OSError, TypeError, ValueError) as error:
        parser.error(str(error))
    print(name, pins["version"], "consistent local build, publisher unverified")
    for key, value in pins.items():
        if key != "version":
            print(key, value)


if __name__ == "__main__":
    main()

"""Build, verify and preview Wollie mini apps."""
import argparse
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .mini import digest, pack, verify
from .mini_preview import preview
from .workflow import MAX_PACKAGE, PUBLISHER, Invalid, decode, require


def verify_release(path):
    """Only a valid signature from Wollie's pinned publisher passes verification."""
    require(path.is_file() and not path.is_symlink(), "Expected a regular package file")
    with path.open("rb") as file:
        raw = file.read(MAX_PACKAGE + 1)
    envelope = decode(raw)
    require(type(envelope) is dict, "Invalid package")
    signed = "signature" in envelope
    key = Ed25519PublicKey.from_public_bytes(PUBLISHER) if signed else None
    app = verify(raw, key)["manifest"]
    print(app["id"], app["version"], digest(raw))
    if not signed:
        raise Invalid("UNVERIFIED · unsigned community package. Review it in Wollie before installing.")
    print("Verified by Wollie")


def main():
    parser = argparse.ArgumentParser(prog="python -m wollie_sdk.mini_cli", description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action, help_text in (
        ("check", "Check local package structure without running scripts or checking server permissions"),
        ("pack", "Build an unsigned package from the three local app files"),
        ("preview", "Preview with local fixtures (service previews run without Docker)"),
        ("verify", "Check a packaged release against Wollie's pinned publisher key"),
    ):
        cmd = commands.add_parser(action, help=help_text)
        cmd.add_argument("source", type=Path, metavar="PACKAGE" if action == "verify" else "DIRECTORY")
        if action in ("pack", "preview"):
            cmd.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "verify":
        verify_release(args.source)
        return
    if args.action == "preview":
        preview(args.source, args.out)
        return
    raw = pack(args.source)
    app = verify(raw, None)["manifest"]
    print(app["id"], app["version"], "unverified", digest(raw))
    if args.action == "pack":
        with args.out.open("xb") as file:
            file.write(raw)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError) as exc:
        raise SystemExit(str(exc)) from None

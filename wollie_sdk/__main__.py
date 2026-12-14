"""Authoring and isolated local preview. The server independently validates packages."""
import argparse
import hashlib
from http.client import HTTPException
from pathlib import Path
import sqlite3

from .github import fetch
from .compatibility import compare
from .workflow import DDL, Invalid, Workflow, canonical, decode, inspect_package, validate


def main():
    parser = argparse.ArgumentParser(prog="python -m wollie_sdk")
    commands = parser.add_subparsers(dest="command", required=True)
    diff = commands.add_parser("compare")
    diff.add_argument("current", type=Path)
    diff.add_argument("candidate", type=Path)
    for name in ("check", "pack", "preview", "verify", "install"):
        p = commands.add_parser(name)
        if name == "install":
            p.add_argument("repository")
            p.add_argument("version")
            p.add_argument("--into", required=True, type=Path)
        else:
            p.add_argument("source", type=Path)
        if name == "pack":
            p.add_argument("--out", type=Path, default=Path("app.wollie"))
        if name == "preview":
            p.add_argument("action", choices=["list","get","create","edit","move","comment"])
            p.add_argument("args", nargs="?", default="{}")
            p.add_argument("--db", type=Path, default=Path("preview.sqlite"))
    args = parser.parse_args()
    if args.command == "compare":
        def manifest(path):
            raw = path.read_bytes()
            return inspect_package(raw)[0] if path.suffix == ".wollie" else validate(decode(raw))
        print(canonical(compare(manifest(args.current), manifest(args.candidate))).decode())
        return
    if args.command in ("verify", "install"):
        installing = args.command == "install"
        raw = fetch(args.repository, args.version) if installing else args.source.read_bytes()
        app, trusted = inspect_package(raw, repository=args.repository if installing else None,
                                       version=args.version if installing else None)
        print(app["repository"], app["version"], hashlib.sha256(raw).hexdigest())
        print("Verified by Wollie" if trusted else "UNVERIFIED · independent publisher")
        if not installing:
            if not trusted:
                raise Invalid("No Wollie signature")
            return
        if not trusted:
            print("This unofficial app was not verified or published by Wollie. It may be malicious, "
                  "mislead you or put data you enter at risk. The author is responsible for this app. "
                  "Install only if you trust the source. Never enter secrets.")
            if input("Type INSTALL to accept this risk and continue: ") != "INSTALL":
                raise Invalid("Cancelled")
        args.into.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (args.into / "app.wollie").open("xb") as f:
            f.write(raw)
        print("Installed in local preview. Use preview on the installed app.wollie file.")
        return
    raw = args.source.read_bytes()
    app = (inspect_package(raw)[0] if args.source.suffix == ".wollie" else validate(decode(raw)))
    if args.command == "check":
        print(app["name"], app["version"], "valid")
    elif args.command == "pack":
        with args.out.open("xb") as f:
            f.write(canonical({"app": app}))
    else:
        params = decode(args.args.encode())
        if not isinstance(params, dict):
            raise Invalid("Expected an object")
        conn = sqlite3.connect(args.db, isolation_level=None)
        try:
            conn.row_factory = sqlite3.Row
            conn.executescript(DDL)
            flow = Workflow(app, conn, 1)
            if args.action == "list":
                result = flow.search(**params)
            elif args.action == "get":
                result = flow.get(**params)
            else:
                result = flow.change(args.action, params, params.pop("record", None), params.pop("revision", None))
            print(canonical(result).decode())
        finally:
            conn.close()


if __name__ == "__main__":
    try:
        main()
    except (OSError, EOFError, HTTPException, sqlite3.Error, ValueError, TypeError) as exc:
        raise SystemExit(str(exc)) from None

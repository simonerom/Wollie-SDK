"""Build portable UI previews with synthetic data."""
import argparse
import html
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .mini import Lab, RECORDS, SERVICE, digest, fixture_for, pack, verify
from .workflow import canonical

# No server, network transport, persistent session or embedding in a production WebView.
# The CLI uses synthetic data. Keep any host-supplied snapshot outside the app package.
_POLICY = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
           "base-uri 'none'; form-action 'none'; connect-src 'none'; object-src 'none'")
_BRIDGE = """
const data = JSON.parse(document.currentScript.previousElementSibling.textContent);
Object.defineProperty(window, 'Wollie', {value: Object.freeze({
  mode: data.mode,
  connections: Object.freeze(data.connections),
  async read(tool, input) {
    const row = data.rows.find(x => x.tool === tool &&
      Object.keys(x.args).length === Object.keys(input).length &&
      Object.keys(x.args).every(k => x.args[k] === input[k]));
    if (!row) throw Error('Read unavailable in this snapshot');
    return JSON.parse(JSON.stringify(row.value));
  }
})});
"""


def preview(source, output):
    # A disposable author identity for local testing, never a publisher certification.
    key = Ed25519PrivateKey.generate()
    raw = pack(source, key)
    author = key.public_key()
    payload = verify(raw, author)
    manifest = payload["manifest"]
    if manifest["contract"] == RECORDS:
        from .records_preview import render_records
        page = render_records(source, raw, author)
        output.write_text(page, encoding="utf-8")
        print(f"{manifest['name']} {manifest['version']} · local sample changes · {len(raw)} bytes · {output}")
        return
    fixture = fixture_for(source)
    if manifest["contract"] == SERVICE:
        from .service_preview import render_service
        page = render_service(raw, author, payload, fixture)
        output.write_text(page, encoding="utf-8")
        print(f"{manifest['name']} {manifest['version']} · offline service · {len(raw)} bytes · {output}")
        return
    lab = Lab(manifest["id"], author, ("sample", "preview"), fixture, contract=manifest["contract"])
    lab.activate(raw, approved_digest=digest(raw))
    session = lab.bind(lab.principal)
    rows = []
    for case in fixture["examples"]:
        value = session.read(case["tool"], **case["args"])
        rows.append({"tool": case["tool"], "args": case["args"], "value": value})
    page = render(session, rows, mode="sample")
    output.write_text(page, encoding="utf-8")
    print(f"{manifest['name']} {manifest['version']} · {len(rows)} reads · {len(raw)} bytes · {output}")


def render(session, rows, *, mode):
    """Build a snapshot for a reviewed local app. The host chooses how to present it."""
    if mode not in ("sample", "read-only"):
        raise ValueError("Invalid preview mode")
    manifest = session.manifest
    snapshot = canonical({"connections": session.connections, "rows": rows, "mode": mode}).decode().replace("<", "\\u003c")
    title = html.escape(manifest["name"])
    inner = (f'<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{_POLICY}">'
             f'<script type="application/json">{snapshot}</script><script>(()=>{{{_BRIDGE}}})()</script>'
             + session.frontend)
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · Wollie SDK</title>
<style>body{{margin:0}}iframe{{display:block;width:100%;height:100vh;height:100dvh;border:0}}</style>
<iframe sandbox="allow-scripts" referrerpolicy="no-referrer" title="{title}" srcdoc="{html.escape(inner,quote=True)}"></iframe>
</html>"""
    return page


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    preview(args.source, args.out)

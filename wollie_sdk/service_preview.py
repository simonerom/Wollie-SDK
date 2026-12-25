"""Preview a local service mini app with fictional connections in a sandboxed frame."""
from html import escape
from importlib.resources import files

from .mini import digest
from .mini_preview import _POLICY
from .services import HOST_FIELDS, PROPOSAL_BYTES, QUERY_BYTES, ServiceLab
from .workflow import canonical


def _literal(value):
    return canonical(value).decode().replace("<", "\\u003c")


_BRIDGE = """
  let sequence = 0;
  const pending = new Map();
  function request(kind, connection, operation, body) {
    return new Promise((resolve, reject) => {
      const id = ++sequence;
      try {
        parent.postMessage({id, kind, connection, operation, body}, '*');
        pending.set(id, {resolve, reject});
      } catch {
        reject(Error('Invalid service request'));
      }
    });
  }
  window.addEventListener('message', e => {
    if (e.source !== parent || !pending.has(e.data?.id)) return;
    const {resolve, reject} = pending.get(e.data.id);
    pending.delete(e.data.id);
    if (e.data.ok) resolve(e.data.result);
    else reject(Error('Service unavailable in this preview'));
  });
  Object.defineProperty(window, 'Wollie', {value: Object.freeze({
    mode: 'service',
    connections: Object.freeze(connections.map(item => Object.freeze(item))),
    actions(connection) {
      return typeof connection === 'string' && Object.hasOwn(actions, connection) ? [...actions[connection]] : [];
    },
    async read(tool, {connection, ...input}) {
      if (!connections.some(c => c.id === connection) || !Object.hasOwn(tools, tool)) throw Error('Unknown tool');
      const fields = tools[tool].inputs;
      if (fields.length !== Object.keys(input).length || fields.some(k =>
        typeof input[k] !== 'string' || !input[k].length || input[k].length > 200)) throw Error('Invalid input');
      let left = 8;
      return wollieBackend({tool, input, context: {}, read: (route, body) => {
        if (--left < 0) throw Error('Read limit');
        return request('query', connection, route, body);
      }});
    },
    query: (connection, operation, body = {}) => request('query', connection, operation, body),
    requestSettings: (connection, section = 'credentials') => request('settings', connection, section, {}),
    proposeService: (connection, operation, body) => request('proposal', connection, operation, body)
  })});
"""


def render_service(raw, author, payload, fixture):
    manifest = payload["manifest"]
    lab = ServiceLab(manifest["id"], author, ("sample", "preview"), fixture)
    lab.activate(raw, approved_digest=digest(raw))
    session = lab.bind(lab.principal)
    actions = {item["id"]: session.actions(item["id"]) for item in session.connections}
    rows = []
    for ref, connection in fixture["connections"].items():
        for row in connection["replies"]:
            result = session.query(ref, row["route"], row["body"])
            rows.append({"connection": ref, "operation": row["route"], "body": row["body"], "result": result})
    child = (f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
             f'<meta http-equiv="Content-Security-Policy" content="{_POLICY}; frame-src \'none\'">'
             f'<script>(()=>{{ const connections={_literal(session.connections)}, actions={_literal(actions)};'
             f'const tools={_literal(manifest["tools"])};'
             + _BRIDGE + '})()</script>'
             + f'<script>const wollieBackend=async function(api){{"use strict";\n{payload["backend"]}\n}};</script>'
             + session.frontend)
    setup = {"actions": actions, "rows": rows, "child": child, "reserved": sorted(HOST_FIELDS),
             "maxRead": QUERY_BYTES, "maxProposal": PROPOSAL_BYTES}
    runtime = files("wollie_sdk").joinpath("service_preview.js").read_text(encoding="utf-8")
    title = escape(manifest["name"])
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{_POLICY}; frame-src 'self'">
<title>{title} · Wollie SDK</title>
<style>
*{{box-sizing:border-box}} body{{margin:0;color:#1a2030;font:15px/1.45 system-ui,sans-serif;
display:flex;flex-direction:column;height:100vh;height:100dvh}}
header{{padding:8px 14px;background:#1a2030;color:white;font-size:14px}}
iframe{{display:block;flex:1;min-height:0;width:100%;border:0}}
details{{max-height:40vh;overflow:auto;background:#fff2cd;padding:10px 14px}}
summary{{cursor:pointer;font-weight:600}} pre{{white-space:pre-wrap;overflow-wrap:anywhere;unicode-bidi:plaintext}}
</style>
<header>Wollie SDK · Offline sample · Changes stay pending in this tab</header>
<iframe id="app" sandbox="allow-scripts" referrerpolicy="no-referrer" title="{title}"></iframe>
<details id="review" hidden><summary id="status"></summary><pre id="details"></pre></details>
<script type="application/json" id="setup">{_literal(setup)}</script>
<script>{runtime}</script></html>"""

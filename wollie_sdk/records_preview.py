"""Generate a local file with a host-owned review and disposable sample data."""
from contextlib import closing
from html import escape
from importlib.resources import files

from .mini import digest, verify
from .mini_preview import _POLICY
from .records import RecordLab, record_fixture
from .workflow import canonical


def _literal(obj):
    return canonical(obj).decode().replace("<", "\\u003c")


# Only the child document contains application code. It can submit a request,
# never a decision. A child message is untrusted even when it came through this API.
_API = """
  let sequence = 0;
  const pending = new Map();
  function request(data) {
    return new Promise((resolve, reject) => {
      const id = ++sequence;
      pending.set(id, {resolve, reject});
      parent.postMessage({id, ...data}, '*');
    });
  }
  window.addEventListener('message', e => {
    if (e.source !== parent || !pending.has(e.data?.id)) return;
    const {resolve, reject} = pending.get(e.data.id);
    pending.delete(e.data.id);
    if (e.data.ok) resolve(e.data.result);
    else reject(Error('Request unavailable'));
  });
  const sized = obj => new TextEncoder().encode(JSON.stringify(obj)).byteLength;
  Object.defineProperty(window, 'Wollie', {value: Object.freeze({
    mode:'sample',
    connections: [{id:'personal', name:'Personal'}],
    async read(tool, {connection, ...input}) {
      if (connection !== 'personal' || !Object.hasOwn(tools, tool)) throw Error('Invalid read');
      const fields = tools[tool].inputs;
      if (fields.length !== Object.keys(input).length || fields.some(k =>
        typeof input[k] !== 'string' || !input[k].length || input[k].length > 200)) throw Error('Invalid input');
      let left = 8;
      const result = await execute({tool, input, context:{}, read:(route, body) => {
        if (--left < 0) throw Error('Read limit');
        return request({kind:'read', route, body});
      }});
      if (!result || typeof result !== 'object' || Array.isArray(result) || sized(result)>32000)
        throw Error('Unexpected tool result');
      return result;
    },
    propose: (action, params) => request({kind:'proposal', action, params})
  })});
"""


def _examples(host):
    records = []
    while True:
        page = host.read("records", {"offset": len(records)})
        for item in page["items"]:
            record = host.read("detail", {"record": item["id"]})
            while record["more"]:
                older = host.read("detail", {"record": item["id"], "offset": len(record["history"])})
                record["history"].extend(older["history"])
                record["more"] = older["more"]
            records.append(record)
        if not page["more"]:
            return records


def render_records(source, raw, author):
    payload = verify(raw, author)
    manifest = payload["manifest"]
    with closing(RecordLab(raw, approved_digest=digest(raw), author=author,
                           fixture=record_fixture(source))) as lab:
        records = _examples(lab)
    child = (f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
             f'<meta http-equiv="Content-Security-Policy" content="{_POLICY}; frame-src \'none\'">'
             f'<script>(()=>{{ const tools={_literal(manifest["tools"])};'
             f'const execute=async function(api){{"use strict";\n{payload["backend"]}\n}};'
             + _API + '})()</script>' + payload['frontend'])
    # Assigning srcdoc via a JSON string avoids interpolating app-provided HTML
    # directly into the privileged preview page.
    data = {"records": records, "model": manifest["model"], "writes": manifest["writes"], "child": child}
    runtime = files("wollie_sdk").joinpath("records_preview.js").read_text(encoding="utf-8")
    title = escape(manifest["name"])
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{_POLICY}; frame-src 'self'">
<title>{title} · Wollie SDK</title>
<style>
*{{box-sizing:border-box}} body{{margin:0;color:#1a2030;font:17px/1.45 system-ui,sans-serif;
display:flex;flex-direction:column;height:100vh;height:100dvh}}
header{{padding:8px 14px;background:#1a2030;color:white;font-size:14px}}
iframe{{display:block;flex:1;min-height:0;width:100%;border:0}}
dialog{{width:min(94vw,560px);max-height:88dvh;overflow:auto;border:0;border-radius:20px;
padding:20px;color:inherit;overflow-wrap:anywhere}} dialog::backdrop{{background:#17192ab8}}
#changes{{margin:18px 0}} h2{{margin:0}} h3{{margin:12px 0 2px;color:#44415e;font-size:15px}}
#changes>*{{display:block;white-space:pre-wrap;unicode-bidi:plaintext}} del{{color:#6b6874}}
footer{{display:flex;justify-content:end;gap:12px;flex-wrap:wrap}}
button{{padding:12px 20px;font:inherit;border:0;border-radius:12px;background:#ececf2}}
#confirm{{background:#4941bd;color:white}}
</style>
<header>Wollie SDK · Sample data only · Reload to reset</header>
<iframe id="app" sandbox="allow-scripts" referrerpolicy="no-referrer" title="{title}"></iframe>
<dialog id="review" aria-labelledby="heading">
<h2 id="heading">Review sample change</h2>
<p>{title} · Temporary records in this browser</p>
<div id="changes"></div>
<footer><button id="cancel" autofocus>Cancel</button><button id="confirm">Confirm</button></footer>
</dialog>
<script type="application/json" id="setup">{_literal(data)}</script>
<script>{runtime}</script></html>"""

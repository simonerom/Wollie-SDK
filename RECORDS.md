# Private records with confirmed writes

Build a standalone mini app using SDK 0.4.0 or later, Python 3.11+ and your own HTML, CSS and JavaScript. The app supplies the state machine, views and allowed changes. Wollie owns the storage, authenticated user, permission checks and confirmation screen. Each installation has its own private records. The app can start empty and works independently of any older workflow app. Use [mini/service-v1](SERVICES.md) for connected services. Its external proposals always require review, regardless of any preferences for private status changes.

## Run a small example

From a checkout of this SDK version, install the package in a clean environment.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
mkdir repairs
cd repairs
```

Save these three files in `repairs`. The app tracks repairs and can propose adding and completing them.

**manifest.json**

```json
{
  "contract": "mini/records-v1",
  "id": "repairs",
  "name": "Repairs",
  "version": "0.1.0",
  "reads": {
    "records": {"collection": "records"},
    "detail": {"collection": "history"}
  },
  "model": {
    "summary": "Track repairs and mark them as finished.",
    "initial": "open",
    "states": {
      "open": {"label": "Open", "closed": false, "next": ["done"]},
      "done": {"label": "Done", "closed": true, "next": ["open"]}
    },
    "priorities": {"normal": "Normal"}
  },
  "writes": ["create", "move"],
  "tools": {
    "repairs": {"description": "List up to 30 open repairs.", "inputs": []}
  }
}
```

**backend.js**

```js
if (api.tool !== 'repairs') throw Error('Unsupported tool');
const {items, more} = await api.read('records', {open_only: true});
return {items, more};
```

**index.html**

```html
<h1>Repairs</h1>
<input id="title" maxlength="120" placeholder="What needs fixing?">
<button id="add">Add</button> <button id="refresh">Refresh</button>
<p id="message" role="status"></p><div id="rows"></div>
<script>
const el = id => document.getElementById(id);
async function load() {
  const page = await Wollie.read('repairs', {connection:'personal'});
  el('rows').replaceChildren();
  for (const item of page.items) {
    const row = document.createElement('p');
    row.textContent = item.title + ' ';
    const button = document.createElement('button');
    button.textContent = 'Finish';
    button.onclick = () => propose('move', {
      record:item.id, revision:item.revision, values:{state:'done'}
    });
    row.append(button);
    el('rows').append(row);
  }
  if (page.more) el('rows').append('Showing the first 30 repairs.');
}
let busy = false;
async function propose(action, params) {
  if (busy) return;
  busy = true;
  try {
    const result = await Wollie.propose(action, params);
    if (result.status === 'cancelled') {
      el('message').textContent = 'Cancelled.';
      return;
    }
    if (action === 'create') el('title').value = '';
    el('message').textContent = 'Saved.';
    await refresh();
  } catch {
    el('message').textContent = 'Could not confirm the outcome. Refresh before retrying.';
  } finally { busy = false; }
}
async function refresh() {
  try { await load(); }
  catch { el('message').textContent = 'Cannot load repairs. Refresh to check the latest state.'; }
}
el('add').onclick = () => propose('create', {values:{title:el('title').value, priority:'normal'}});
el('refresh').onclick = refresh;
refresh();
</script>
```

Check the package and generate the local preview.

```sh
python -m wollie_sdk.mini_cli check .
python -m wollie_sdk.mini_cli preview . --out preview.html
python -m wollie_sdk.mini_cli pack . --out app.wollie
```

Open `preview.html` in a browser. Enter “Replace a tire”, choose Add and cancel the review. No record should appear. Choose Add again, confirm and then use Finish. Each change requires its own confirmation. Reloading the page resets the sample data. The browser runs the reviewed app inside a sandboxed frame. The parent page simulates the record store and owns the sample confirmation dialog. Use only fictional data and reviewed code. No network, private server or Docker is required for this browser preview.

To seed the preview, optionally add `fixtures.json`. This file stays outside the release. Use up to 100 example records and up to 64 combined moves and comments per record. Each move follows an allowed transition. Fixtures represent pre-existing data, independent of which writes the app offers.

```json
{"records":[{"title":"Repair a bicycle","priority":"normal","due":"2031-02-01",
             "details":"Check both tires","comments":["Front tire is flat"],"moves":[]}]}
```

## Contract reference

- Keep exactly the manifest fields shown above. The package contains only the manifest, backend and HTML. The 32 KiB limit includes the JSON envelope and any signature. Use a short lower-case app identifier beginning with a letter, followed by letters, digits or single underscores, at most 20 characters. Avoid a trailing underscore. Use a three-part numeric version.
- Declare both read routes exactly as shown. A records app can access only its own records. Provider URLs, other apps, account IDs, host tokens and arbitrary database access are outside the contract.
- The model defines a summary, one open initial state, two to ten reachable states including a closed state, and one to ten priorities. State and priority identifiers use lower-case letters, digits and underscores and start with a letter. A transition must lead to a distinct declared state. Use stable IDs across versions.
- Declare a nonempty subset of `create`, `edit`, `move`, `comment` without duplicates. There is no delete action. Closing or cancelling an item uses a transition and keeps its history.
- Define one to eight read tools as in [the mini app guide](MINI_LAB.md). Each receives an input object with the declared string fields. The HTML calls `Wollie.read(tool, {connection:'personal', ...inputs})`. The backend receives `api.tool`, `api.input`, `api.context` and `api.read`. Use at most eight sequential reads per invocation. Return one JSON object within 32,000 UTF-8 bytes.
- For a list use `api.read('records', {offset, query, state, open_only})`. All fields are optional. The result has `items`, `more`, `states` and `priorities`. Each item has `id`, `title`, `priority`, `due`, `state` and `revision`. Search matches titles and details. Increase offset by 30 for each page when more is true.
- For details use `api.read('detail', {record, offset})` with the record ID and an optional history offset. The result includes the list fields, `details`, `updated`, allowed next state IDs in `next`, up to 20 history entries in `history`, and `more`. History entries have `kind`, `body`, `happened` and `revision`, most recent first.

## Requesting a change

Call `Wollie.propose(action, params)` from the HTML after an explicit user action. The browser preview sets `Wollie.mode` to `sample`. A compatible installed client uses `confirmed-writes`. The app never gets the host's approval token. It cannot provide a confirmation message, approve its own proposal or choose a destination. The host checks the active installation, model, declared writes and current revision. It generates the review from validated data. There is no write method in `backend.js`.

| Action | Required parameters | Values |
| --- | --- | --- |
| `create` | `{values}` | Required title and priority ID. Optional details and due date. The initial state comes from the model. |
| `edit` | `{record, revision, values}` | Changed fields among title, details, priority and due. An empty string clears details or due. |
| `move` | `{record, revision, values}` | `{state:'next_state_id'}` from the current record's allowed transitions. |
| `comment` | `{record, revision, values}` | `{text:'A new comment'}` |

Keep the exact record ID and integer revision returned by the host. A title has 1–120 characters. Details and comments have a maximum of 400 characters. Dates use YYYY-MM-DD. A comment must contain text. Send only the declared fields.

The promise resolves to `{status:'confirmed', record}` after a successful change or `{status:'cancelled'}` after cancellation. Re-read records after a successful change. On rejection or interruption show the problem and refresh before retrying. Never automatically resubmit a change. A proposal expires after ten minutes. Revocation, a new installation or a newer record revision invalidates stale requests.

## Test the host contract

The SDK's `RecordLab` provides a fresh SQLite database in memory and separate methods for the **test host**. Approval belongs only to the host. Do not expose `confirm` or `cancel` to the mini app. Each proposal binds its exact inputs to one installation. Run this from the example directory.

```python
from contextlib import closing
from pathlib import Path
from wollie_sdk.mini import digest, pack
from wollie_sdk.records import RecordLab

raw = pack(Path("."))
with closing(RecordLab(raw, approved_digest=digest(raw), accept_unverified=True)) as host:
    review = host.prepare("create", {"title":"Replace a tire", "priority":"normal"})
    assert not host.read("records", {})["items"]
    assert review["title"] == "Replace a tire"
    saved = host.confirm(review["token"], review["digest"])["record"]
    proposal = host.prepare("move", {"state":"done"}, saved["id"], saved["revision"])
    host.cancel(proposal["token"], proposal["digest"])
    assert host.read("detail", {"record":saved["id"]})["state"] == "open"
```

The Python test host accepts `fixture=record_fixture(Path("."))` from `wollie_sdk.records`. To test the actual backend, call `host.bind(host.principal).read("repairs", connection="personal")`. This optional Python integration uses [the pinned Docker runtime](MINI_LAB.md#start-here). The isolated worker has no app database or host network access.

## Install and distribute

Use Wollie build 196 or later with an HTTPS server supporting `mini/records-v1`. Build 195 supports only the earlier read-only mini contract. A new installation can start empty. If a compatible earlier workflow is available, the host may also offer a one-time copy during review. A copy does not keep the two archives synchronized.

For personal use, import the contents of `app.wollie` through the package review screen. For GitHub distribution publish one exact `app.wollie` asset under the matching stable `vX.Y.Z` release, following the [installation button guide](README.md#add-an-install-button). Use a separate release channel for an older workflow if existing clients still depend on its Latest release. Each new version needs a fresh review.

An unsigned package requires explicit user acceptance. The SDK's `verify` command checks a publisher signature without granting access to the app. Signed records packages use a separate signature domain from read-only packages. Signing never bypasses confirmation.

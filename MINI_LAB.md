# Custom mini apps · mini/read-v1

For private records with confirmed edits, follow the [mini/records-v1 guide](RECORDS.md). For reviewed changes to connected services, see [mini/service-v1](SERVICES.md). The read-only contract below remains unchanged.

The [v0.3.0 preview announcement](https://github.com/simonerom/Wollie-SDK/releases/tag/v0.3.0) describes the client and host requirements. Develop from an app directory with Python 3.11+ and use Docker for offline previews. You do not need the private host repository or a production login.

## Start here

Create a working directory, install the pinned SDK and obtain the local preview runtime once.

```sh
mkdir my-project-list
cd my-project-list
python3 -m venv .venv
. .venv/bin/activate
python -m pip install https://github.com/simonerom/Wollie-SDK/archive/refs/tags/v0.4.0.zip
docker pull node:22-bookworm-slim@sha256:bb1bfa8eeb0ecbb463fc52f1b689d147b73f53cc57ab6cf0d22eb27504e27070
```

Save the four files below in the working directory. This example lists project titles and indicates when the host only returned the first page. It uses fictional data for the preview. On a paired server it requires the Projects app and the current user's permission to access projects.

## Create an app

Each app ships three files. The package limit is 32 KiB including JSON encoding and signature. There are no build scripts, Python imports or downloaded native modules.

**manifest.json**

```json
{
  "contract": "mini/read-v1", "id": "project_list", "name": "Project list", "version": "0.1.0",
  "reads": {"items": {"collection": "projects"}},
  "tools": {"recent": {"description": "Show titles of up to 30 recently updated personal projects.", "inputs": []}}
}
```

A tool gets a required opaque `connection` and every listed input as a nonempty string of up to 200 characters. Do not list `connection` in inputs. Keys are lowercase letters, digits and internal underscores, starting with a letter. Use at most 21 characters and avoid double underscores. Up to 8 tools, 6 inputs per tool and 12 routes are allowed.

**backend.js**

```js
if (api.tool !== 'recent') throw Error();
const {items, more} = await api.read('items', {});
if (!Array.isArray(items) || typeof more !== 'boolean') throw Error();
return {titles: items.map(x => x.title), more};
```

The backend is an async function body. Read `api.tool`, `api.input` and the selected connection's non-secret `api.context`. Await each `api.read` in sequence. The offline worker has no network or mounted host directory. Stay within eight reads per invocation, 4 KiB request objects and 64 KiB replies. Return one JSON object within 32,000 UTF-8 bytes. The local runtime requires the same pinned Docker image on every run.

**index.html**

```html
<h1>My projects</h1><p id="status">Loading…</p><ul id="titles"></ul>
<script>
const statusLine = document.getElementById('status');
Wollie.read('recent', {connection:'personal'}).then(({titles, more}) => {
  statusLine.textContent = more ? 'First 30 projects' : (titles.length ? '' : 'No projects yet');
  for (const title of titles) {
    const item = document.createElement('li');
    item.textContent = title;
    document.getElementById('titles').append(item);
  }
}).catch(() => { statusLine.textContent = 'Projects unavailable'; });
</script>
```

Write an HTML fragment with inline styles and scripts. Display provider text with textContent. `Wollie.mode` is sample or read-only. The preview has no authenticated live API. It matches calls against previously computed results. Handle missing results, revoked grants and partial lists explicitly. A browser preview is only for audited local sources.

**fixtures.json** stays outside the package. For this example use

```json
{
  "allow": {"items":{"collection":"projects"}},
  "connections":{"personal":{"name":"Sample", "context":{}, "replies":[
    {"request":{"collection":"projects"}, "body":{}, "response":{"items":[{"title":"Example project"}],"more":false}}
  ]}},
  "examples":[{"tool":"recent","args":{"connection":"personal"}}]
}
```

A recorded reply is keyed by the exact descriptor and body. There is no network fallback. The host must explicitly provide any collection used with live data.

## Check and preview

```sh
python -m wollie_sdk.mini_cli check .
python -m wollie_sdk.mini_cli preview . --out preview.html
```

Open `preview.html` and look for “Example project”. The check command validates package structure only. It cannot check which resources or permissions a particular host has. Preview runs the example calls in Docker. Review any downloaded source before running it and use fictional fixtures only. For a multi-connection example see [the standalone Argo app](https://github.com/simonerom/Wollie-App-Argo).

## Host services

A read can also declare `{"method":"POST","url":"https://api.example.org/account/list"}`. The provider package can propose a separate connector policy for operator review. Only an independently approved policy can bind a route to an OAuth resource. The operator pins the exact methods, hosts, body fields, membership constraints, response projection and session bootstrap. Bearer tokens, refresh tokens and private session headers stay inside trusted host services. The pilot only supports approved public HTTPS resources, fixed routes, JSON replies and read-only actions.

An installation binds an author key or explicit community consent, a package digest, a family and member, and a set of scoped connections. The host supplies the exact read map, a live authorization callback and a transport. A prior session becomes invalid after an update or revocation. Test rejected requests and cross-account isolation with fake data before seeking real access. A new endpoint, broader projection or package digest requires a new review. A request for a capability does not grant it.

## Install with the development client

On an iPhone or Mac running a build that includes MiniReader, pair with a server that exposes mini_read_v1. From your app directory, build the release asset.

```sh
python -m wollie_sdk.mini_cli check .
python -m wollie_sdk.mini_cli pack . --out app.wollie
```

The pack command creates an unsigned local `app.wollie` and prints its SHA-256 digest. It refuses to overwrite an existing file. Open **Apps → Discover → Import a package** and paste the contents. To publish, upload `app.wollie` as a public GitHub release asset under a stable tag matching the manifest, for example `v0.1.0`. Choose **Install from GitHub**, enter the repository and select the release. A README link can use the existing HTTPS installer page with your own repository name and exact version.

```md
[Install in Wollie](https://simonerom.github.io/Wollie-releases/install/#your-name/your-repo/0.1.0)
```

The host checks the downloaded package before displaying a review. Unsigned releases need a separate risk acknowledgement. Any replacement must go through review again. A new approval or revocation invalidates prior sessions. The user can revoke access from **Apps**. The backing data survives revocation.

## Verify a downloaded release

```sh
python -m wollie_sdk.mini_cli verify app.wollie
```

This command checks the package without executing it or contacting GitHub. It exits successfully only if the release carries a valid signature from Wollie's pinned publisher key. An unsigned community build prints its digest and reports `UNVERIFIED` with a nonzero exit status. Such builds remain installable through the explicit community review. A present but invalid signature fails verification and blocks installation. The signature covers the canonical mini app payload, including the manifest and both source files. It does not authenticate the distribution repository, grant permissions or guarantee that the app is safe.

## Runtime and data sources

The client executes the HTML fragment and the async function body inside a sandboxed web frame. The device does not require Docker. The app can request JSON reads through the declared interface. It cannot provide URLs, credentials or account IDs to the host. A literal closing script tag inside backend.js is rejected. The offline preview continues to use Docker and synthetic fixtures.

The host recognizes these complete route maps today. An arbitrary collection name or HTTPS endpoint will not become available merely because an app requests it.

| reads declaration | Available data |
| --- | --- |
| `{"items":{"collection":"holdings"}}` | Personal balances and cached EUR quotes |
| `{"items":{"collection":"reminders"}}` | Open reminders |
| `{"items":{"collection":"projects"}}` | Personal project summaries and counts |
| `{"items":{"collection":"meals"}}` | Recent meal entries |
| `{"items":{"collection":"drafts"}}` | Draft subjects and status |
| `{"records":{"collection":"records"},"detail":{"collection":"history"}}` | A workflow chosen by the user. Call records with an empty object, detail with a record ID in the record field |
| Exact approved school connector map | Classes and calendar in individually selected schools |

For collections use the personal connection, an empty body for items and handle the more flag on partial pages. The host checks both installation and data permissions on each read. Native writes and automatic chat tool discovery are outside this client pilot.

## Compatibility

Use SDK v0.3.0 or a compatible later version. The `mini/read-v1` preview needs both MiniReader on the device and `mini_read_v1` on the paired server. A newer SDK alone cannot add this support to older installations.

The [workflow/v1 guide](README.md#stable-contract--workflowv1) covers editable apps and their own verification command. A mini app can read a selected workflow's records only while that workflow remains installed and enabled. Keep its original workflow release channel available. Existing clients follow GitHub's Latest release for updates, so use a separate repository for a mini app that reads a workflow. Publishing a mini app as the workflow's Latest release breaks those update checks.

This preview replaces the unpublished mini/read-lab-v0 experiment. Use a named map in `fixtures.allow` matching `manifest.reads` and rebuild local packages. Published workflow/v1 packages, records, histories and rollback rules are unchanged. The CLI cannot publish, connect a real account or modify an installation.

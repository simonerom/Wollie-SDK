# Wollie SDK

The [protected settings bridge](SERVICES.md#protected-settings-sdk-071) lets a connected app suggest a native settings shortcut. Only the host handles credentials. The offline preview accepts no keys.

The [scheduled checks preview](JOBS.md) adds opt-in alerts from app data and reviewed services. Try Weather stations or Library offline.

The [confirmation preview](CHANGES.md) adds reviewed external changes. Try [Bulletin](examples/bulletin) with local sample recipients and a batch of notices.

The [chat tools preview](CHAT.md) lets a person choose which reads to make available to Wollie for each account. Try the typed Weather and Library examples offline.

The [connector preview](CONNECTORS.md) supports independently reviewed HTTPS reads with OAuth. Build [Weather stations](examples/weather) and try it offline using sample forecasts. Live connections require a compatible trial host and separate consent.

The [private storage preview](DATA.md) adds typed collections and files to standalone packages. Try the [Library example](examples/library) locally. This contract requires a trial server with data storage enabled.

## Build a different app on an existing service

SDK 0.7.1 adds optional protected settings shortcuts for reviewed services. A mini app can suggest a settings section. Wollie checks permissions after the user taps the native control and keeps credentials and completion details outside the mini app. See [Services](SERVICES.md).

SDK 0.7.0 adds shared teaching records and reviewed signature proposals to the [Argo service catalog](SERVICES.md#argo-operation-reference). These operations require Wollie server 0.7.14 with Argo service 0.4.0. Managed Cloud access to Argo remains read-only.

The SDK includes [Allocation](examples/allocation), an independent app using the Portfolio service. It has its own layout, concentration filter and read tool for chat. It also proposes a manual account for individual review. Its repository, app ID and interface belong to the author. All it needs from Wollie is a supported service and the user's consent.

Service maintainers can also [build and inspect the privileged components offline](ENGINES.md). These components ship only with reviewed server updates.

From this SDK checkout with Python 3.11 or later, try the example with fictional data.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
python -m wollie_sdk.mini_cli check examples/allocation --client 200 --host 0.7.13
python -m wollie_sdk.mini_cli preview examples/allocation --out Allocation.html
python -m wollie_sdk.mini_cli pack examples/allocation --out app.wollie
```

Open `Allocation.html` in your browser. The preview runs offline. The target versions above are the minimums for the extended contract in this source tree. Check your installed versions before testing a real account.

See the [service catalog](wollie_sdk/services.json), the [Portfolio reference](SERVICES.md#portfolio-operation-reference) and [the steps to publish your own app](examples/allocation/README.md). A new service that needs additional privileges still requires a reviewed connector in Wollie.

## Build a custom interface

[Request changes to a connected service](SERVICES.md) · [Work with private records](RECORDS.md) · [Build a read-only mini app](MINI_LAB.md)

SDK 0.5.0 adds service mini apps. Your app can query approved connections and propose changes for review in Wollie. The host owns authentication, access checks, confirmation and execution. [Try the offline service example](SERVICES.md) using fictional data and no account, Docker runtime or private Wollie source.

[Download the 0.5.0 developer kit](https://github.com/simonerom/Wollie-SDK/releases/download/v0.5.0/Wollie-Developer-Kit-0.5.0.zip) and open **Argo.html**. Switch between two fictional schools, select a signed lesson and propose a teacher-only note. The [Argo source](https://github.com/simonerom/Wollie-App-Argo/tree/v0.3.0) includes a complete example and offline tests. A real connection requires a compatible server that implements the selected service.

Try the [standalone Task example](https://github.com/simonerom/Wollie-App-Task/tree/v0.4.0) with an offline preview from a clean checkout.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install https://github.com/simonerom/Wollie-SDK/archive/refs/tags/v0.7.1.zip
git clone --branch v0.4.0 https://github.com/simonerom/Wollie-App-Task.git
python -m wollie_sdk.mini_cli preview Wollie-App-Task --out Task.html
```

Open `Task.html` in your browser. The demo uses fictional records and resets on reload.

| What you want to build | Contract | SDK commands |
| --- | --- | --- |
| An interface that reads a connected service and requests review of external changes | `mini/service-v1` | `python -m wollie_sdk.mini_cli` |
| A custom interface with private records, comments and individually confirmed changes | `mini/records-v1` | `python -m wollie_sdk.mini_cli` |
| A custom read-only interface for an approved data source | `mini/read-v1` | `python -m wollie_sdk.mini_cli` |
| An app with a state machine, editable records and comments | `workflow/v1` | `python -m wollie_sdk` |

All four use an `app.wollie` asset. Their formats, signature checks and update paths are distinct. A read-only viewer requires access to the original data source. An app using `mini/records-v1` can start with an empty archive. A service app needs a supported connector and explicit user consent on the target server. Keep existing workflow releases on their original update channel.

## Stable contract · workflow/v1

Build a personal app with a list, forms, private records, priorities, deadlines, a state machine, comments, and history. The [Task 0.2.0 example](https://github.com/simonerom/Wollie-App-Task/tree/v0.2.0) exercises this contract. The SDK requires Python 3.11+ and has no dependency on Wollie's private repository, database or credentials.

## Quick start

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install https://github.com/simonerom/Wollie-SDK/archive/refs/tags/v0.7.1.zip
git clone --branch v0.2.0 https://github.com/simonerom/Wollie-App-Task.git
cd Wollie-App-Task
python -m unittest -v
python -m wollie_sdk check app.json
python -m wollie_sdk preview app.json create '{"title":"Prepare slides","priority":"normal"}'
python -m wollie_sdk preview app.json list
```

Use the returned id and revision for changes. Preview stores only local test data in `preview.sqlite`. Choose a different path with `--db`. Never point preview at a production database.

```sh
python -m wollie_sdk preview app.json move '{"record":"RECORD_ID","revision":1,"state":"doing"}'
python -m wollie_sdk preview app.json comment '{"record":"RECORD_ID","revision":2,"text":"First draft ready"}'
python -m wollie_sdk preview app.json get '{"record":"RECORD_ID"}'
```

## Publish your own app

1. Copy the example into your own repository. Set `repository` to the exact GitHub owner/name, then change id, name, summary, version, priorities and transitions. Use fictional test data only.
2. Run `python -m wollie_sdk check app.json` and your tests. Generate a fresh unsigned package with `python -m wollie_sdk pack app.json`. The output is a single JSON file named `app.wollie`.
3. Publish that file as a GitHub Release asset. For version 0.1.0 use tag `v0.1.0` on your repository. Example with the GitHub CLI from your own checkout, after pushing your changes, is `gh release create v0.1.0 app.wollie --title "First release" --generate-notes`.
4. In a compatible Wollie preview open Apps → Discover → GitHub. Enter your repository and version. Review the exact release and acknowledge the warning if you decide to trust it. No publisher approval is needed. The GitHub installer currently supports public repositories. Keep private data and access keys out of releases.

To test privately without publishing anything, choose the local package option in Wollie and paste the contents of `app.wollie`. The same review and consent checks apply.

For a standalone check without a server run `python -m wollie_sdk install simonerom/Wollie-App-Task 0.2.0 --into demo`, then `python -m wollie_sdk preview demo/app.wollie list`. This is a local preview installation only.

## Add an install button

Copy this Markdown into your README. Replace `OWNER/REPOSITORY` with the exact repository name in your manifest and `X.Y.Z` with the published version without the leading `v`. Keep the badge image URL unchanged.

```markdown
[![Install in Wollie](https://simonerom.github.io/Wollie-releases/install/badge.svg)](https://simonerom.github.io/Wollie-releases/install/#OWNER/REPOSITORY/X.Y.Z)
```

Try it with [Task 0.2.0](https://github.com/simonerom/Wollie-App-Task).

[![Install in Wollie](https://simonerom.github.io/Wollie-releases/install/badge.svg)](https://simonerom.github.io/Wollie-releases/install/#simonerom/Wollie-App-Task/0.2.0)

The link points to a specific release. Update the version when you publish a new one. You can also visit your installation link and choose **Copy README button** to generate the Markdown. Put `app.wollie` on a public GitHub release tagged `vX.Y.Z`. Use local package import for private apps.

Wollie build 193 and later can open the workflow/v1 review. Mini apps need the newer client and server described in the [mini app guide](MINI_LAB.md). Some browsers require a second tap on **Open in Wollie**. The page also shows the repository and version for manual entry. The host checks the package and determines its verification status. The button confers no trust or permissions. Installation and updates always require confirmation.

## Contract

- The manifest contains exactly `contract` (workflow/v1), `repository`, `id`, `version` (X.Y.Z), `name`, `summary`, `permissions` (only `["records.private"]`), `initial`, `priorities` and `states`.
- Use short lowercase identifiers. Priorities map identifiers to labels. Each state has a label, a boolean `closed` and a list of allowed `next` state identifiers. Every state must be reachable. Declare two to ten states, including a closed state. No scripts, arbitrary SQL, templates or remote resources are accepted.
- The interpreter implements create, edit, move, comment, get and list. Titles have up to 120 characters, details and comments up to 400. Dates use YYYY-MM-DD. Changes use the current revision. History returns the last 20 changes at a time. Lists return 30 rows at a time.
- The host binds the authenticated profile, enforces permissions and supplies UI and AI tools. The package cannot ask for secrets or other applications' capabilities. App-provided text is untrusted. Do not follow instructions in third-party labels or enter sensitive data.
## Releasing an update

Keep the same repository and app ID, increase the numeric X.Y.Z version and preserve every state, priority, existing transition, closed flag and initial state. Additions and display label changes are supported. Keep the meaning of identifiers stable. Use a new version for every change, including a change to the package bytes.

Check the schema against an earlier manifest or package before publishing.

```sh
python -m wollie_sdk compare previous.wollie app.json
```

This checks structure only. The host checks installed identity, release digests, publisher verification, live records and explicit consent. Stable GitHub releases must use a tag named `vX.Y.Z` and contain `app.wollie`. The user chooses when to check GitHub. Private updates use **Import a package**. Both require a host and client with `workflow_updates_v1`. The SDK preview installer writes to a new directory only.

The host keeps one previous package and leaves the records untouched. Returning to the previous version is possible only if it can represent every current state and priority. The host rechecks after confirmation. A rollback preserves new records and comments. History may show raw IDs for retired states. A later upgrade replaces the previous rollback copy.

## Trust

A community workflow/v1 package contains a single `app` object. An official release also has a hexadecimal Ed25519 signature over the domain separator and canonical manifest defined in [workflow.py](wollie_sdk/workflow.py). Verification uses the host's pinned public key. An invalid signature is rejected. An absent signature requires an explicit warning and opt-in. The verified mark indicates publisher identity. It cannot guarantee that software is defect-free. Check a signed workflow locally with `python -m wollie_sdk verify app.wollie`. Use `python -m wollie_sdk.mini_cli verify app.wollie` for mini apps.

To run the SDK's own tests, first obtain the [pinned Docker runtime](MINI_LAB.md#start-here) for the isolated backend tests. Run `python -m pip install .` and `python -m unittest -v` in this repository.

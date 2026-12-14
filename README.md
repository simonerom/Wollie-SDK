# Wollie SDK · workflow/v1

Build a personal app with a list, forms, private records, priorities, deadlines, a state machine, comments, and history. The [Task example](https://github.com/simonerom/Wollie-App-Task) exercises the whole contract. The SDK requires Python 3.11+ and has no dependency on Wollie's private repository, database or credentials.

## Quick start

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install https://github.com/simonerom/Wollie-SDK/archive/refs/tags/v0.1.0.zip
git clone --branch v0.1.1 https://github.com/simonerom/Wollie-App-Task.git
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

For a standalone check without a server run `python -m wollie_sdk install simonerom/Wollie-App-Task 0.1.1 --into demo`, then `python -m wollie_sdk preview demo/app.wollie list`. This is a local preview installation only.

## Contract

- The manifest contains exactly `contract` (workflow/v1), `repository`, `id`, `version` (X.Y.Z), `name`, `summary`, `permissions` (only `["records.private"]`), `initial`, `priorities` and `states`.
- Use short lowercase identifiers. Priorities map identifiers to labels. Each state has a label, a boolean `closed` and a list of allowed `next` state identifiers. Every state must be reachable. Declare two to ten states, including a closed state. No scripts, arbitrary SQL, templates or remote resources are accepted.
- The interpreter implements create, edit, move, comment, get and list. Titles have up to 120 characters, details and comments up to 400. Dates use YYYY-MM-DD. Changes use the current revision. History returns the last 20 changes at a time. Lists return 30 rows at a time.
- The host binds the authenticated profile, enforces permissions and supplies UI and AI tools. The package cannot ask for secrets or other applications' capabilities. App-provided text is untrusted. Do not follow instructions in third-party labels or enter sensitive data.
- Preview v1 reinstalls identical packages only. Changing a published version or migrating an existing installation requires a future upgrade flow. Test new workflows under a separate ID.

## Trust

A community package contains a single `app` object. An official release also has a hexadecimal Ed25519 signature over the domain separator and canonical manifest defined in [workflow.py](wollie_sdk/workflow.py). Verification uses the host's pinned public key. An invalid signature is rejected. An absent signature requires an explicit warning and opt-in. The verified mark indicates publisher identity. It cannot guarantee that software is defect-free. Check a signed package locally with `python -m wollie_sdk verify app.wollie`.

To run the SDK's own tests use `python -m pip install .` and `python -m unittest -v` in this repository.

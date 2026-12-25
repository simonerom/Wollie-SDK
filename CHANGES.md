# Confirmed changes for a connected service

A mini app can propose a group of changes to one connected account. The person reviews all recipients and values together in Wollie and makes one decision. Only the family host can send the request. The model, package backend and HTML have no approval tool.

This trial extends [connector/v1](CONNECTORS.md) with an optional `changes/v1` policy. A provider must support conditional writes, idempotency, durable receipts and a complete read of the group. Keep providers that cannot meet those requirements on read access or use a separately reviewed adapter.

## Try Bulletin offline

Follow [the lab setup](MINI_LAB.md), then run these commands from the SDK checkout.

```sh
python -m wollie_sdk.mini_cli check examples/bulletin
python -m unittest test_changes
python -m wollie_sdk.mini_cli pack examples/bulletin --out bulletin.wollie
```

[Bulletin](examples/bulletin) uses a fictional club with two recipients. The HTML shows their notices. The lab tests prepare the batch without contacting a real provider. To see the same preview data from Python, run this example from the SDK root.

```python
from pathlib import Path
from wollie_sdk import mini

source = Path("examples/bulletin")
raw = mini.pack(source)
fixture = mini.fixture_for(source)
lab = mini.Lab("bulletin", None, ("sample", "preview"), fixture, contract=mini.CONNECTOR)
lab.activate(raw, approved_digest=mini.digest(raw), accept_unverified=True)
session = lab.bind(lab.principal)
body = session.read("notices", connection="demo", group="club")
for item in body["items"]:
    item["visibility"] = "team"
preview = session.preview_change("demo", "update_notice", body)
print(preview["rows"])
```

## Declare the provider contract

Start from the [complete manifest](examples/bulletin/manifest.json). Add up to eight distinctly named operations under `connector.changes.operations`. The host validates each one against the approved document. For example, Bulletin defines this update.

```json
{
  "url": "https://api.example.org/notices",
  "method": "POST",
  "scopes": ["notices.write"],
  "action": "update",
  "read": "board",
  "receipt": "receipt",
  "visibility": ["private", "team"],
  "max_batch": 32
}
```

- Use a fixed HTTPS endpoint on the reviewed resource host. The operation has exactly one action, `create`, `update` or `delete`. Declare the smallest scopes required for each operation. Include their union in the OAuth policy. All changes to the connector, including visibility, limits or request semantics, require a new policy review and pin.
- The snapshot GET accepts `group` and returns that group and its complete `items` array. Use unambiguous, stable identifiers for the group, each target and each recipient. These values are 1–100 ASCII letters, digits, hyphens or underscores. Do not rely on a display name to select a person. Keep every field that could change in the projected data.
- The request body contains `group` and 1–32 distinct targets in `items`, subject to the declared limit and a 15,000-byte compact JSON limit. Each item must supply its target, recipient and expected revision. Use revision zero for a new target and a positive safe integer for an existing target. For creation and update send the full visibility and all 1–16 declared fields. Values can be text up to 2,000 characters, booleans, safe integers or finite numbers within the safe integer range. Deletion accepts just target, recipient and revision. The host reads the current values for review.
- The provider receives a single JSON POST containing `operation`, `group` and `items`, with the approved request digest in the `Idempotency-Key` header. The provider must authorize the account, check the exact recipient, enforce the action and all expected revisions atomically, and reject the entire batch on a conflict. It must protect against duplicate application of the same key. Return a bounded JSON acknowledgement.
- The receipt GET takes `request_id` equal to that key. Return the same ID and a status of `pending`, `applied` or `rejected`. Terminal receipts must be durable. For applied writes, a new full snapshot must show every reviewed value and a higher revision, or the absence of every deleted target. A rejection is definitive only with the unchanged original snapshot.

## Host and chat integration

The operator must review the real endpoint behavior independently of the publisher signature. Both self-hosted Raspberry Pi and Cloud family hosts need the connector prerequisites plus `WOLLIE_MINI_WRITES=1`. The default is off. Look for `mini_changes_v1` on the family profile. The SDK cannot enable the service.

1. For a [chat proposal](CHAT.md), include the operation names under `chat.proposals`. Enable chat tools and grant each desired operation for the specific connection. Reads and proposals are separate grants. The model can ask for a draft through a `draft_v1_` tool. It receives a pending status and an item count. It cannot confirm, cancel or retrieve an approval token.
2. A trusted client can prepare a review with `POST /api/v1/miniapps/changes/prepare`, passing `tool`, `generation`, `connection`, `operation` and `body`. To edit an existing draft include its `previous` object with `token` and `digest`. Successful replacement invalidates the old decision atomically. Review the replacement again. Keep these endpoints and approval data outside the package bridge.
3. On the originating device, request `GET /api/v1/confirmations?change_review=true`. Display the account, destination, operation, every before and after value, visibility, recipient and expiry from the host. A review is valid for one hour. Never group independent drafts into one decision.
4. Send only `token`, `digest` and a decision of `approve` or `cancel` to `POST /api/v1/miniapps/changes/resolve`. A stale review requires a fresh draft. On timeout, fetch the review again. Use only `verify` to reconcile an uncertain outcome. Verification reads the receipt and snapshot without resending the operation. Pending, partial or contradictory results keep the affected targets on hold. Separate targets can proceed.
5. If the account is unavailable or the connection is about to be replaced, check outstanding results at the provider before disconnecting. A new connection or restored backup cannot authorize or resume an old review. Check the original service before creating another request after recovery.

The trial uses simulated services. Native connection setup and permission management, live provider qualification and a public rollout are separate steps.

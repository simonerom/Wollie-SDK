# Connected services · mini/service-v1

A service mini app can read named operations on a connection the user selects. It can ask Wollie to review a proposed change on that connection. The app receives a pending receipt. Only the trusted host can ask the user for a decision, perform the approved operation and verify the outcome.

The first integration is [Argo](https://github.com/simonerom/Wollie-App-Argo). A compatible host can offer schools that belong to the current teacher on that server. Selecting a school authorizes the reviewed package to use that connection within the host's limits. The package never gets the OAuth tokens. Two schools can have identically named classes. Keep the opaque connection ID alongside each selected class, clear the view and drafts on a school change, and discard late replies from a previous selection.

## Declare compatibility and chat reads

[Allocation](examples/allocation/manifest.json) is a working versioned manifest. Choose your own `id`, name and release version. Use the existing service ID for access to that service. Ask only for the operations you need. The host supplies the consent text, operation labels, data category and connection choices.

To use version checks, add **both** `summary` and `requires` to a `mini/service-v1` manifest. The summary is one printable line of up to 240 characters with no surrounding whitespace. It describes the app to users and chat. The following example accepts service API 1 and schema 1 with client build 200 and host 0.7.13 or newer.

```json
{
  "summary": "Explore how much each priced position contributes to the portfolio.",
  "requires": {
    "api": 1,
    "min_client": 200,
    "min_host": "0.7.13",
    "schema_min": 1,
    "schema_max": 1
  }
}
```

Use a numeric three-part host version. All other fields in `requires` are positive integers up to 999999999. The service API must match exactly. The live schema must fit both the host's supported range and your app's inclusive range. Check that you support each version before widening that range. The stricter client and host minimums apply. The versions above concern the extension. Existing manifests without either field retain their original compatibility rules.

For an app that only reads, declare `"writes": []` with these fields. To allow chat to read a specific operation, add `"route"` to a tool with empty `inputs`. The chosen operation must appear in both the manifest's `reads` and the service's `chat_reads`. This example belongs inside `tools`.

```json
{
  "allocation_snapshot": {
    "description": "Read the first holdings page for this profile, with prices and account coverage.",
    "inputs": [],
    "route": "assets"
  }
}
```

Chat sends an empty object to this read for the chosen connection. The host applies the current grant and calls the service directly. Package JavaScript stays in the isolated interface. The UI can use `Wollie.read` to run a local read adapter or `Wollie.query` to request pages. If the first response has a continuation, a single chat read covers only the first page. Keep labels and returned content separate from instructions. Leave off `route` for UI-only tools. The declaration never authorizes chat to change data.

The [SDK snapshot](wollie_sdk/services.json) lists operations and compatibility requirements. The following checks are local and run without a Wollie account.

```sh
python -m wollie_sdk.mini_cli check examples/allocation
python -m wollie_sdk.mini_cli check examples/allocation --client 200 --host 0.7.13
python -m wollie_sdk.mini_cli check examples/allocation --catalog wollie_sdk/services.json
```

The first check compares an extended manifest with the bundled snapshot. The second also tests a target build and server release. The third accepts a local snapshot such as one supplied by a newer host. These checks cover operation names and versions. The server independently checks its policy, field types, connections and permissions. A catalog, preview or package cannot grant access. Packing validates the structure independently so authors can target a newly published connector. The preview uses the fictional operations from `fixtures.json`. To test a chat read in a bound `ServiceLab` session, use `session.chat_read("personal", "allocation_snapshot")`.

## Build a local example

The example uses a fictional library with two branches. One branch allows reservation proposals and the other permits reading only. A compatible production server must implement a service before an installed app can use it. The library exists only in this offline example.

From a checkout of this SDK version, use Python 3.11 or later.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
mkdir library
```

Save these four files under `library`. The first three go into the package. The last supplies sample data to the offline host.

**manifest.json**

```json
{
  "contract": "mini/service-v1",
  "id": "reading_room",
  "name": "Reading room",
  "version": "0.1.0",
  "service": "library",
  "reads": {"books": {"operation": "books"}},
  "writes": ["reserve"],
  "tools": {"titles": {"description": "List books in this branch.", "inputs": []}}
}
```

**backend.js**

```js
if (api.tool !== 'titles') throw Error('Unknown tool');
return api.read('books', {});
```

The example below queries the UI bridge directly. A call to `Wollie.read` can also run the supplied backend as a read adapter. The host chooses which tools to expose to chat.

**index.html**

```html
<h1>Reading room</h1>
<label>Branch <select id="branch"></select></label>
<ul id="books"></ul>
<p id="status" role="status"></p>
<script>
const selector = document.querySelector('#branch');
const list = document.querySelector('#books');
const report = document.querySelector('#status');
for (const {id, name} of Wollie.connections) selector.add(new Option(name, id));
let view = 0;
async function load() {
  const request = ++view, connection = selector.value;
  list.replaceChildren();
  report.textContent = 'Loading…';
  try {
    const {items} = await Wollie.query(connection, 'books');
    if (request !== view) return;
    const allowed = Wollie.actions(connection).includes('reserve');
    report.textContent = allowed ? '' : 'This branch is read-only.';
    for (const book of items) {
      const row = document.createElement('li');
      row.textContent = book.title + ' ';
      list.append(row);
      if (!allowed) continue;
      const button = document.createElement('button');
      row.append(button);
      button.textContent = 'Request reservation';
      button.onclick = async () => {
        if (button.disabled || request !== view) return;
        button.disabled = true;
        try {
          const receipt = await Wollie.proposeService(connection, 'reserve', {book: book.id});
          if (receipt.status !== 'pending_confirmation' || receipt.saved !== false) throw Error();
          if (request === view) report.textContent = 'Waiting for your review in Wollie.';
        } catch {
          if (request === view) report.textContent = 'Check Wollie before trying again.';
        }
      };
    }
  } catch {
    if (request === view) report.textContent = 'Books unavailable.';
  }
}
selector.onchange = load;
load();
</script>
```

**fixtures.json**

```json
{
  "allow": {
    "service": "library",
    "reads": {"books": {"operation": "books"}},
    "writes": ["reserve"]
  },
  "connections": {
    "north": {
      "name": "North",
      "context": {},
      "replies": [
        {"route": "books", "body": {}, "response": {"items": [{"id": "42", "title": "North atlas"}]}}
      ]
    },
    "south": {
      "name": "South",
      "context": {"writes": []},
      "replies": [
        {"route": "books", "body": {}, "response": {"items": [{"id": "42", "title": "South atlas"}]}}
      ]
    }
  },
  "examples": [{"connection": "north", "route": "books", "body": {}}]
}
```

Check the package and build the preview.

```sh
python -m wollie_sdk.mini_cli check library
python -m wollie_sdk.mini_cli pack library --out app.wollie
python -m wollie_sdk.mini_cli preview library --out ReadingRoom.html
```

Open `ReadingRoom.html`. Choose North, request a reservation, then inspect the latest proposal in the preview footer. Switch to South. The book has the same ID and a different title, and the reservation button disappears. Reload to clear the preview. Only use reviewed local source and fictional data. The offline preview replays exact reads and never sends requests to a provider. It does not emulate provider-specific validation or grant real approval.

## Interface

| Call | Effect |
| --- | --- |
| `Wollie.mode` | `'service'` on a service UI |
| `Wollie.connections` | An array of `{id, name}` pairs for this installation. Treat IDs as opaque and names as untrusted display text. |
| `Wollie.actions(connection)` | An array of currently offered proposal operations for that connection. Use it to hide or disable controls. The host rechecks permissions on use. |
| `await Wollie.query(connection, operation, body = {})` | Reads the named operation. Select one connection explicitly. The response schema belongs to the service. |
| `await Wollie.read(tool, {connection, ...input})` | Invokes the package's named read adapter with up to eight query calls on the selected connection. |
| `await Wollie.proposeService(connection, operation, body)` | Requests trusted review of a single operation. A pending receipt does not imply execution or success. |

An accepted request for the example returns `{"status":"pending_confirmation","saved":false,"operation":"reserve"}`. There is no app-facing confirm, batch approval or execution method. Leave the original data visible until a fresh read confirms a change. If the result is uncertain, check the host's review queue and the service before trying again. Never retry a write automatically. An individual user preference for private record status changes cannot waive provider confirmation.

## Boundaries

- Declare one service and 1–24 read operations. Each entry must have the exact form `"books":{"operation":"books"}`. Writes list 1–16 distinct operation names, separate from the reads. Versioned manifests can also request zero writes. The host maps names to trusted implementations. Packages cannot supply provider URLs, credentials or code for a provider write.
- Service, app, tool, input and operation IDs use up to 21 lower-case letters, digits and internal underscores. Start with a letter. Avoid repeated underscores. Declare 1–8 tools with descriptions up to 180 characters and up to six unique input names each. The host supplies the connection.
- Request bodies are JSON objects. Keep queries within 4,096 UTF-8 bytes and proposals within 28,672 bytes. Omit owner, authentication, connection, permission and decision fields. Service validators impose additional rules. Handle refused, unavailable, stale and read-only connections explicitly.
- Use `textContent` for service data. Keep passwords, signed links, real documents, personal records and tokens out of code, fixture files and preview pages.
- A package remains limited to 32 KiB including JSON encoding and any signature. The Ed25519 signature covers the bytes `b"Wollie mini service v1\0"` followed by the canonical UTF-8 payload. Other contract signatures cannot be reused. Checking structure, verifying the publisher and approving a specific installation are separate steps.
- On upgrade, keep the same app ID and repository and increase the version. Existing read-only consent cannot authorize writes. A user must review the new capabilities and select connections on a compatible server. Retain the previous app and access to the original records until the new path has been tested. A package replacement cannot undo actions already submitted to a provider.

## Portfolio operation reference

Use the service ID `portfolio`. It offers one personal connection on the selected server and profile. Get its opaque ID from `Wollie.connections`. The [Allocation example](examples/allocation) uses just `assets` and `add_account`. The [full Portfolio example](https://github.com/simonerom/Wollie-App-Portfolio/tree/v0.2.0) shows additional queries and forms.

| Read | Body | Response |
| --- | --- | --- |
| `assets` | `{}`, then `{"cursor":"…"}` for each next page | The first page includes `accounts`, `total`, `rules`, `asOf`, `balancesAsOf`, `stale` and `overlapCount`. Each page has `items` and `next`. |
| `asset` | `symbol` and `coin` from the row's `symbol` and `coinId` | Holding, plan, per-account balances and market information where available |
| `account` | Numeric account `id` and optional `offset` from the prior page's `next` | `items`, `revision`, `readAt` and `next` |
| `history` | `currency` of `usd`, `eur` or `btc` and `range` of `24h`, `7d`, `30d`, `90d`, `180d`, `1y` or `all` | Selected `range`, `available` ranges and `points` |
| `transactions` | Wallet `id`, `chain`, `category`, `since`, `until` and optional `cursor` | Check `status` and `complete`. On success, use `items` and follow `next` even on an empty page. |

For assets, a zero quantity marks a watch. An unpriced holding may have a null `value` and `sharePct`. Display missing prices and possible overlaps separately. Preserve the first page's metadata. Follow a nonempty `next` as an opaque, temporary cursor on the same connection. Bound the number of pages and flag partial coverage. Only `assets` is available as a direct chat read in this snapshot.

For transactions use UTC dates in `YYYY-MM-DD` format with an inclusive start and exclusive end. The recognized chain identifiers are `eth`, `base`, `polygon`, `arb`, `op`, `btc`, `sui`, `sol`, `iotex` and `bsc`. Choose a category of `transactions`, `tokens` or `internal`. Coverage varies by network. Keep all filters unchanged when supplying a cursor. An unavailable or unsupported query gives no evidence that the wallet was inactive.

| Proposal | Body fields |
| --- | --- |
| `add_account` | `label` for a new manual account, trimmed, 1–40 characters |
| `rename_account` | `id`, `rev`, `label` |
| `refresh_account` | `id` and `rev` of a wallet |
| `set_account_coin` | Manual account `id`, `rev`, `symbol` and decimal string `amount`. Zero requests removal of the balance. |
| `follow_coin` | `symbol` of 1–15 letters or digits |
| `set_small` | Boolean `hide` |
| `set_rules` | `rev` from `rules.revision`, `rules` text and `news_wait_min` as a string of minutes up to 1440 |
| `set_plan` | `symbol`, `coin`, `rev` from `plan.at` or `"none"` for no prior plan, `thesis`, `wrong_if`, `size_rule`, `reentry_rule`, decimal string `level` or an empty string, and `level_close` of `4h` or `1d` |

For account proposals take `rev` from the account's `updatedAt` or its detail's `revision`. Use the exact values read for the record under review. A stale revision requires a new read and review. Queries and proposals can be denied if a service is paused, an account becomes unavailable or the user loses access. Keep wallet credentials out of the app. These operations cannot send funds or execute trades.

## Argo operation reference

Use the service ID `argo`. Choose a subset of the following operations that fits the app's purpose. A configured account can be read-only even when the package declares writes. Use the connected school's own data and permissions. Never borrow IDs or cached data from another school. Check `Wollie.actions(connection)` before offering each proposal. On the first managed Cloud integration, Argo changes remain disabled.

Use calendar dates in `YYYY-MM-DD` format and local times in `HH:MM`. Send actual JSON booleans. Omit absent fields. Do not send explicit nulls. The host supplies the owner and provider connection. An ID is opaque and must come from the corresponding query.

| Query | Body fields |
| --- | --- |
| `classes` | `date` |
| `events`, `students`, `class_teachers`, `assessments` | `class_id`, `date` |
| `journal` | `date` and at least one of `class_id` and `class_label`. Use the exact class label. |
| `attendance` | `class_id`, `date` and optionally `period` (1–24) |
| `assessment_grades` | `class_id`, `date`, `subject_id`, `assessment_id` |
| `colleague_journal`, `shared_assessments`, `oral_marks` | `class_id`, `date`. Shared topics and signatures on the day, visible colleague tests through that day, or visible oral marks on that day, respectively. |
| `shared_grades` | `class_id`, `date`, `subject_id`, `assessment_id` from a shared assessment |
| `signature_subjects` | `class_id`, `date`, `period` (1–24). Lists available extra subjects. |
| `timetable`, `entry_reasons`, `noticeboard`, `school_schedule` | Empty object |
| `notice_detail` | `message_id` |
| `lessons` | `class_id`, `start`, `end` |
| `receptions` | `start`, `end` |

Keep date spans within 370 days. For list responses with a `next_offset`, repeat the identical query with that value in `offset` to fetch the next page. Check the returned school before rendering. Keep missing grades, missing attendance and unknown event visibility distinct from explicit values. Use the trusted host for attachments and account management.

Class proposals require `class_id` and `date`. For timed events supply both `start_time` and `end_time`. Topics, homework, entries and grades require `lesson_id` from the exact signed journal row. Multiple subjects can occupy the same numbered period.

The five shared-record and signature queries and four signature proposals require Argo service 0.4.0. Shared marks can be unavailable even for a visible assessment. Never infer a missing grade or absence from unavailable data. Each signature review covers one personal period in the current school year through today. Use didUP directly for protected lessons. A switch adds and verifies the new signature first. If interrupted, inspect both rows in didUP before further action.

| Proposal | Additional fields and constraints |
| --- | --- |
| `create_event` | `description`, `visible_to_families` and optional times |
| `update_event` | `event_id` and at least one change among `description`, `visible_to_families`, `target_date` or both times. Keep the original `date`. |
| `delete_event` | `event_id` of the selected event |
| `sign_lesson`, `unsign_lesson` | `period` and `lesson_id` of the current teacher's exact unsigned or signed row respectively |
| `add_signed_lesson` | `period` and `subject_id` from `signature_subjects` for that period |
| `switch_lesson` | `period`, original signed `lesson_id` and new `subject_id` from `signature_subjects` |
| `lesson_topic` | `scope` (`class` or `teacher`), `description` and optional `mode` (`append` or `replace`). For a class topic, optional `private_description` adds separate teacher-only text. |
| `lesson_homework` | `scope`, `description` and optional `mode`. Class homework supports `slot` (1–3) and `due_date` or `clear_due_date`. Teacher-only homework uses slot 1 and has no due-date fields. |
| `create_entry` | `student_id`, `time`, `reason_code` from the school's available reasons, and `needs_justification`. Absences are read-only. |
| `record_grades` | `assessment_type` (`written`, `practical`, `oral`), `grades` (1–60 rows with `name` and `grade`), `visible_to_families`, `counts_for_average` and `description` (optional for oral). Send a single proposal for the group. |

Two proposals apply to a school without a class ID.

- `create_reception` requires `date`, `start_time`, `end_time`, `opens_days_before`, `closes_days_before`, `booking_time` and either `capacity` or `slot_minutes`. For a repeating schedule, add both `until` and `weekdays` (distinct values from 1–6). `location` is optional.
- `set_school_schedule` updates local bell times in Wollie. Supply either `bells` (rows with `first`, `last`, `start`, `end`) or `start_time`, `period_minutes` and `period_count` with optional `breaks` (rows with `start`, `end` and optional `resume_at`). Both forms support `timezone` and `closed` dates. This setting leaves the register unchanged.

For private lesson notes send `scope: "teacher"`. Never use the class field as a fallback. Only show an action as complete after verifying the result in the trusted host. A review can be declined, expire, or become stale if access changes.

## Test in Python

```python
from pathlib import Path
from wollie_sdk.mini import digest, fixture_for, pack
from wollie_sdk.services import ServiceLab

source = Path("library")
principal = ("sample-family", "reader")
host = ServiceLab("reading_room", None, principal, fixture_for(source))
raw = pack(source)
host.activate(raw, approved_digest=digest(raw), accept_unverified=True)
client = host.bind(principal)
assert client.query("north", "books")["items"][0]["title"] == "North atlas"
assert client.actions("south") == []
receipt = client.propose_service("north", "reserve", {"book": "42"})
assert receipt["saved"] is False
host.revoke()
```

The lab requires an exact match between the approved service declaration and `fixtures.json`'s `allow` object. Each query matches a single fixture by connection, operation and exact JSON body. Missing or duplicate samples fail. Each entry in `examples` must resolve to a fixture read. A connection can restrict writes with `context.writes`. Omit this field to simulate all declared writes. For deterministic date-sensitive previews, `context.date` may carry a fictional YYYY-MM-DD date, exposed as `connection.date` in the preview only. Use at most eight sample connections and 32 examples in a fixture file up to 32 KiB.

## Personal services in development

These four 0.3.0 examples require host 0.7.20, client build 207 and schema 1. The published 0.7.0 SDK can check each example against a current service catalog with `--catalog services.json`. Check the destination before installation. Use the connection returned by Wollie. Each person grants access separately. Disabling a package leaves its records in the same service store.

| Service | First page available to chat | Further queries in the app | Reviewed proposals |
| --- | --- | --- | --- |
| `reminders` | `agenda` | Filter by `open` or `done`. Query `shared` for titles and access levels. Dates follow the displayed time zone. | Create, edit or reschedule a single reminder, add an advance alert, complete one occurrence, reopen, snooze or delete. Deleting a series also removes future occurrences. |
| `projects` | `projects` | Filter by `active` or `archived`. Query `sections` and `contents` with the project reference, optionally filtering contents by `kind` or `section`. Use `shared` for shared titles. | Create or rename a project, add categories, update instructions, add a fact, archive or reopen. Display the project's usage instructions first. |
| `diet` | `meals` | Select a calendar day or query `weights`. Query `week` for seven days ending on the requested date. Days without entries are absent. | Add, edit or remove meals and weights. Pass the original goal version and an integer `delta` in kcal relative to energy needs, from −400 through +400 in steps of 100. |
| `email` | `drafts` | Filter by `saved` or `pending_confirm`. Query `accounts` for mailbox checks without addresses, raw errors or secrets. | Rename a saved draft's subject. Only the native editor can change a pending envelope or submit a message. Never automatically retry an uncertain delivery. |

List reads return `items`, `more` and the server's local `today`. Pages start at 1. Reset paging after a filter change. Pass the original `id` and opaque `version` for an existing row. Never supply an owner ID. When a record changes during review, fetch the current row and let the person review a fresh proposal. Check the grant and the list of allowed actions on each open. A proposal receipt only indicates that approval was requested.

### Protected views

Declare `open_view` in the manifest reads. Call it in response to a gesture. An accepted request shows a separate native button. The package receives only a readiness signal. A further tap revalidates the record and opens a specific trusted screen. URLs, commands and confirmation tokens are never accepted as destinations. Keep a manual option available on devices without health access.

| Service | Screen | Additional fields |
| --- | --- | --- |
| Reminders | `reminder`, `shared` | Reminder or shared title reference. Use the native editor for custom repeats, alerts and family sharing. |
| Projects | `project`, `shared` | Project or shared title reference. Membership and category controls stay in the native detail. |
| Projects | `document`, `fact` | Project reference and `item` from the contents list. Full file access and export stay with Wollie. |
| Diet | `week`, `settings`, `health` | None. Profile details and device permissions stay in Wollie. |
| Email | `accounts`, `review` | None for accounts. For review, pass a pending draft reference only if `reviewable` is true. |

```js
const connection = Wollie.connections[0].id;
const { items } = await Wollie.query(connection, 'projects', {});
const { id, version } = items[0];
await Wollie.query(connection, 'open_view', { screen: 'project', id, version });
```

Offline fixtures illustrate requests with fictional data. They cannot open protected views or validate operating system permissions.

## Protected settings (SDK 0.7.1)

Use the optional host bridge to suggest a system-owned settings button for a granted
connection. For example, a user configuring a personal provider key can choose this button.

    if (typeof Wollie.requestSettings === 'function') {
      await Wollie.requestSettings(connection.id, 'credentials')
    }

A trusted service determines which sections exist. The supported names are
`credentials` (default), `accounts`, `plans`, `attachments` and `recovery`.
Unsupported requests are rejected. Older clients may omit the method. Direct the
user to Wollie settings in that case. Never render your own password field.

The only receipt is `{"status":"shortcut_requested"}`. It says nothing about whether
the user tapped the button or saved anything. An independent native tap rechecks the
current grant and opens a host-owned surface outside the web document. No URL, provider,
owner ID, input field or secret can be supplied. Normal permissions still apply.
No chat tool, network scope, approval, or new write is granted. The offline lab
simulates the receipt only via `session.request_settings(connection, section)`.

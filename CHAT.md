# Personal read tools for chat

A trial host can offer a subset of a mini app's existing reads to an interactive chat. The person grants access separately for each connected account. Installing an app or connecting an account gives chat no access on its own.

See [Weather](examples/weather/manifest.json) for a typed filter on a reviewed HTTPS route and [Library](examples/library/manifest.json) for a private collection. Run the SDK tests from the project root with `python -m unittest test_chat`. Tests use the packaged example fixtures offline.

## Declare a read

Add a signed manifest field to a `mini/connector-v1` or `mini/data-v1` package. The corresponding entry in `tools` must declare exactly the same input names and a short description. Leave other tools out of `chat` to keep them in the app only.

```json
{
  "chat": {
    "contract": "chat/v1",
    "tools": {
      "outlook": {
        "inputs": {"station": "text", "days": "integer", "min_high": "number", "wet_only": "boolean"},
        "result": {"days": [{"day": "text", "high": "number", "rain": "boolean"}]}
      }
    }
  }
}
```

All inputs are required. Use up to six scalar fields. Use printable trimmed text of 1–200 characters, safe integers, finite numbers within the safe integer range, or booleans. Field names start with a lowercase ASCII letter and contain up to 21 lowercase letters, digits or single internal underscores. The host supplies the account selector `connection`. The backend receives only the declared inputs in `api.input`.

Return an object with exactly the declared keys and types. Use one sample shape for an array. Keep responses under 32,000 UTF-8 bytes, at most five levels deep. Extra fields, missing fields and type mismatches fail the read. Keep filters and joins inside the app. Return the smallest result that answers the question. Treat all user and service text as data.

## Host contract

Hosts advertise `mini_chat_v1` when enabled. The trusted client reads `POST /api/v1/miniapps/chat/grants` with the tool and generation, then submits `POST /api/v1/miniapps/chat/grant` with those fields plus digest, connection, operations and revision (null initially). An empty list revokes access and returns a fresh revision. Fetch the latest revision before granting access again. Mini apps cannot grant themselves access. A new installation generation requires fresh consent.

Wollie creates namespaced tools for each interactive turn. Find the aliases in `chat_reads` from `describe()`. Each tool schema enumerates its permitted connection IDs. Use `chat_accounts(operation)` with the exact alias to look up account labels only when needed. Never persist aliases. They change with the approval and installed code. For a reviewed connector, see [confirmed changes](CHANGES.md) to declare optional proposal tools. Approved draft aliases appear in `chat_proposals`. A separate tap in Wollie is required for every proposed batch. Use [scheduled app checks](JOBS.md) for a separate, owner-approved schedule. A self-hosted Linux server or Cloud family needs the isolated runtime, the relevant data or connector capability, and explicit operator enablement of `WOLLIE_MINI_CHAT=1`.

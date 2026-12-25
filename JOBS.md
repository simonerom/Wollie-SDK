# Scheduled app checks · jobs/v1 preview

Let a person schedule a read from [private app data](DATA.md) or a [reviewed connection](CONNECTORS.md). Weather counts rainy days in the forecast. Library checks for unfinished books. Installation alone starts no work. The host owns the schedule and delivers alerts only to the person who set it up.

## Declare a read

Add a `jobs` section alongside `tools` in the package manifest. The [Weather manifest](examples/weather/manifest.json) contains this example.

```json
{
  "jobs": {
    "contract": "jobs/v1",
    "tools": {
      "rain_check": {
        "inputs": {"station": "text"},
        "result": {"notify": "boolean", "value": "integer"}
      }
    }
  }
}
```

- Use an existing tool on a `mini/data-v1` or `mini/connector-v1` package. Match all input names exactly. Typed inputs follow the [chat schema](CHAT.md). A shared tool must use the same schema in both places. Each use has independent consent.
- Return exactly the declared fields. `notify` is a required boolean. You can also declare one numeric `value` of type `integer` or `number`. When false, the host records a quiet check. When true, Wollie can save the person's alert title and optional number in their chat. Alert titles should explain the number without revealing private details.
- A check can use the installed app's existing read permissions for that account. It cannot change records, send free-form messages, select recipients or propose actions. Keep the read safe to repeat after an interruption. Return true for every occurrence that should generate an alert. Separate scheduled occurrences can report the same value.

## Try it offline

From the SDK repository, run `python3 -m unittest test_jobs`. To inspect one example in Python with the SDK prerequisites installed, run the following from the same directory.

```python
from pathlib import Path
from wollie_sdk import mini

source = Path("examples/weather")
raw = mini.pack(source)
lab = mini.Lab("weather", None, ("sample", "preview"), mini.fixture_for(source),
               contract=mini.verify(raw, None)["manifest"]["contract"])
lab.activate(raw, approved_digest=mini.digest(raw), accept_unverified=True)
session = lab.bind(lab.principal)
preview = session.preview_check("demo", "rain_check", {"station": "hill"},
                                {"kind": "interval", "minutes": 30}, now=1000)
assert preview == {"next_at": 2800, "result": {"notify": True, "value": 1}}
```

This runs one read against the example fixture and computes the next UTC second. It creates no timer or notification. Use only a trusted local example in the SDK lab. See [Library](examples/library/manifest.json) for a check with no inputs.

## Host behavior

This is an opt-in trial for Cloud families and self-hosted Linux servers, including Raspberry Pi 4 GB and above. Operators enable the isolated runtime, the relevant data or connector feature and `WOLLIE_MINI_JOBS=1`. The client checks for `mini_jobs_v1`. In **Jobs → App checks**, a person with app management rights selects the tool and account, supplies inputs and a title, chooses a time and optionally enables generic push notifications. The person can pause, resume or delete a check there. A completed one-time check cannot be resumed.

| Schedule | Example | Meaning |
| --- | --- | --- |
| Once | `{"kind":"once","at":2000000000}` | A future Unix second |
| Interval | `{"kind":"interval","minutes":30}` | Every 15–1440 whole minutes, starting after one interval |
| Daily | `{"kind":"daily","time":"08:30","zone":"Europe/Rome"}` | Local time in a named time zone |
| Weekly | `{"kind":"weekly","time":"08:30","zone":"Europe/Rome","weekday":0}` | Monday is 0 and Sunday is 6 |

The host uses the first occurrence of a repeated local time and shifts a missing time forward by the daylight-saving gap. Timing is approximate. A single host timer polls every 30 seconds. After downtime each overdue schedule checks the latest state once, preserving the original interval. Resuming a paused schedule starts from the new approval time. Transient read failures allow up to three attempts with backoff. The chat message and the next occurrence commit together. Optional push follows once, subject to notification preferences and quiet hours. Push delivery is best effort.

Each person can keep four schedules per app and sixteen overall. The family limit is 64. Paused and completed checks count until removed. Each person's app gets 192 attempts and 24 chat alerts per UTC day. Exhausting attempts defers reads until the next UTC day. Excess alerts are suppressed. Deleting a schedule leaves that day's counters intact. These checks use neither AI tokens nor AI job slots. Regular reminders remain independent.

Revoking a device or losing access prevents further delivery under that authorization. Disconnecting an account, disabling or replacing the installation, or restoring a family invalidates the affected schedules. Review the current installation and create new schedules as needed. Packages never run a background service of their own.

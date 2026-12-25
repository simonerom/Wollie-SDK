"""Public jobs/v1. A package declares a check. Only a person sets a schedule."""
from datetime import datetime, timedelta
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import chat_model


def _check(ok):
    if not ok:
        raise ValueError("Invalid job contract or schedule")


def validate(manifest):
    jobs = manifest["jobs"]
    _check(type(jobs) is dict and jobs.keys() == {"contract", "tools"}
           and jobs["contract"] == "jobs/v1")
    # Use the same typed read ABI without granting interactive chat access.
    chat_model.validate({**manifest, "chat": {"contract": "chat/v1", "tools": jobs["tools"]}})
    for name, spec in jobs["tools"].items():
        _check(spec["result"] in ({"notify": "boolean"}, {"notify": "boolean", "value": "number"},
                                  {"notify": "boolean", "value": "integer"}))
        shared = manifest.get("chat", {}).get("tools", {}).get(name)
        _check(shared is None or shared == spec)


def _zone(schedule):
    name = schedule["zone"]
    _check(type(name) is str and len(name) <= 64
           and re.fullmatch(r"[a-zA-Z0-9_+-]+(?:/[a-zA-Z0-9_+-]+)*", name)
           and name.split("/")[0] not in ("posix", "right", "localtime", "posixrules"))
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, OSError):
        raise ValueError("Unknown time zone") from None


def next_time(schedule, after, *, anchor=None):
    """First occurrence strictly after a UTC second. Missed intervals never drift."""
    _check(type(schedule) is dict and type(after) is int)
    kind = schedule.get("kind")
    if kind == "once":
        _check(schedule.keys() == {"kind", "at"} and type(schedule["at"]) is int
               and 0 < schedule["at"] < 4102444800)
        return schedule["at"] if schedule["at"] > after else None
    if kind == "interval":
        _check(schedule.keys() == {"kind", "minutes"} and type(schedule["minutes"]) is int
               and 15 <= schedule["minutes"] <= 1440)
        period = schedule["minutes"] * 60
        start = after if anchor is None else anchor
        return start + max(1, (after - start) // period + 1) * period
    keys = {"kind", "time", "zone"}
    if kind == "weekly":
        keys.add("weekday")
        _check(type(schedule.get("weekday")) is int and 0 <= schedule["weekday"] <= 6)
    _check(kind in ("daily", "weekly") and schedule.keys() == keys
           and type(schedule["time"]) is str and re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", schedule["time"]))
    hour, minute = map(int, schedule["time"].split(":"))
    zone = _zone(schedule)
    day = datetime.fromtimestamp(after, zone).date()
    # Use the first occurrence of a repeated local time. A gap rolls forward by its size.
    for offset in range(8):
        date = day + timedelta(days=offset)
        if kind == "weekly" and date.weekday() != schedule["weekday"]:
            continue
        slot = int(datetime(date.year, date.month, date.day, hour, minute, tzinfo=zone, fold=0).timestamp())
        if slot > after:
            return slot
    raise ValueError("No matching date")

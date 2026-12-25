"""Offline schedules for two independently packaged typed reads."""
from datetime import datetime
from pathlib import Path
import unittest

from wollie_sdk import job_model, mini


def sample(app):
    source = Path(__file__).parent / "examples" / app
    raw = mini.pack(source)
    fixture = mini.fixture_for(source)
    manifest = mini.verify(raw, None)["manifest"]
    lab = mini.Lab(app, None, ("sample", "preview"), fixture, contract=manifest["contract"])
    lab.activate(raw, approved_digest=mini.digest(raw), accept_unverified=True)
    return lab.bind(lab.principal)


class JobTests(unittest.TestCase):
    def test_examples(self):
        for app, connection, check, inputs in (("weather", "demo", "rain_check", {"station": "hill"}),
                                               ("library", "personal", "unfinished", {})):
            result = sample(app).preview_check(connection, check, inputs,
                                               {"kind": "interval", "minutes": 30}, now=1000)
            self.assertEqual(result, {"next_at": 2800, "result": {"notify": True, "value": 1}})

    def test_no_extra_effects(self):
        session = sample("weather")
        with self.assertRaises(mini.Invalid):
            session.preview_check("demo", "week", {"station": "hill"}, {"kind": "once", "at": 500}, now=1)
        for key in ("url", "message", "push", "recipient", "schedule"):
            doc = session.manifest
            doc["jobs"]["tools"]["rain_check"][key] = "x"
            with self.assertRaises(mini.Invalid):
                mini._validate(doc)

    def test_rejects_bad_schedules(self):
        for schedule in ({"kind": "interval", "minutes": 14}, {"kind": "interval", "minutes": True},
                         {"kind": "daily", "time": "25:01", "zone": "Europe/Rome"},
                         {"kind": "weekly", "time": "08:00", "weekday": 7, "zone": "UTC"},
                         {"kind": "daily", "time": "08:00", "zone": "../localtime"},
                         {"kind": "once", "at": 1000, "extra": True}):
            with self.assertRaises(ValueError):
                job_model.next_time(schedule, 100)

    def test_daylight_saving(self):
        def stamp(iso):
            return int(datetime.fromisoformat(iso).timestamp())
        spec = {"kind": "daily", "time": "02:30", "zone": "Europe/Rome"}
        at_gap = job_model.next_time(spec, stamp("2026-03-29T00:00:00+01:00"))
        self.assertEqual(at_gap, stamp("2026-03-29T03:30:00+02:00"))
        at_fold = job_model.next_time(spec, stamp("2026-10-25T00:00:00+02:00"))
        self.assertEqual(at_fold, stamp("2026-10-25T02:30:00+02:00"))
        self.assertEqual(job_model.next_time(spec, at_fold), stamp("2026-10-26T02:30:00+01:00"))

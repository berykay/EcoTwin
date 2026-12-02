"""ReportingEvaluation: daily energy at 24:00, weekly compliance at the week's end and at the
end of the run (UR-PM-01..03), and the figures of an Evaluation Log (IF-12)."""

from __future__ import annotations

from datetime import datetime, timedelta

from app.twin.compare import EvaluationLog
from app.twin.control import RoomLimits
from app.twin.reporting import ReportingEvaluation, day_start, week_start

T0 = datetime.fromisoformat("2026-11-09T09:00:00+03:00")    # a Monday


class FakeStore:
    def __init__(self):
        self.rows = []
        self.calls = []

    def daily_energy(self, run_id, start, end):
        self.calls.append(("day", start, end))
        return {"classroom-1": 2.5, "office-1": 0.4}

    def weekly_compliance(self, run_id, start, end, limits):
        self.calls.append(("week", start, end))
        return {"classroom-1": (900, 0.93, 0.91), "office-2": (0, None, None)}

    def write_metrics(self, rows):
        self.rows += rows


def test_day_and_week_boundaries():
    assert day_start(T0) == datetime.fromisoformat("2026-11-09T00:00:00+03:00")
    assert week_start(T0 + timedelta(days=3)) == datetime.fromisoformat("2026-11-09T00:00:00+03:00")


def test_energy_is_written_at_midnight_and_compliance_at_the_end_of_the_week():
    store = FakeStore()
    reporting = ReportingEvaluation(store)
    reporting.reset("run-a", {"classroom-1": RoomLimits()})
    # steps end at their simulated_at: the step ending exactly at 24:00 still belongs to Monday
    for minutes in range(1, 15 * 60 + 1):
        reporting.step_closed("run-a", T0 + timedelta(minutes=minutes))
    assert store.rows == []                                   # 24:00 reached, the day is not over yet
    reporting.step_closed("run-a", T0 + timedelta(minutes=15 * 60 + 1))   # first step of Tuesday
    assert [r["period_kind"] for r in store.rows] == ["day", "day"]
    assert store.rows[0]["period_start"] == datetime.fromisoformat("2026-11-09T00:00:00+03:00")
    assert store.rows[0]["energy_kwh"] == 2.5 and store.rows[0]["source"] == "twin"
    assert store.calls[0][1:] == (datetime.fromisoformat("2026-11-09T00:00:00+03:00"),
                                  datetime.fromisoformat("2026-11-10T00:00:00+03:00"))
    # the week ends Sunday 24:00: a step in the next Monday closes the week
    reporting.step_closed("run-a", datetime.fromisoformat("2026-11-16T00:01:00+03:00"))
    weeks = [r for r in store.rows if r["period_kind"] == "week"]
    assert [r["room_id"] for r in weeks] == ["classroom-1", "office-2"]
    assert weeks[0]["occupied_minutes"] == 900 and weeks[0]["comfort_compliance"] == 0.93
    assert weeks[1]["comfort_compliance"] is None             # no Occupied Minutes: no ratio (UR-UX-06)


def test_the_run_end_closes_the_open_day_and_week():
    store = FakeStore()
    reporting = ReportingEvaluation(store)
    reporting.reset("run-a", {})
    reporting.step_closed("run-a", T0 + timedelta(minutes=1))
    reporting.step_closed("run-a", T0 + timedelta(minutes=2))
    assert store.rows == []
    written = reporting.run_ended("run-a")
    assert {r["period_kind"] for r in written} == {"day", "week"}
    assert reporting.run_ended("run-a") == []                 # only once


def test_a_store_failure_does_not_stop_the_step():
    class Broken(FakeStore):
        def daily_energy(self, *a):
            raise RuntimeError("database down")

    reporting = ReportingEvaluation(Broken())
    reporting.reset("run-a", {})
    reporting.step_closed("run-a", T0)
    assert reporting.step_closed("run-a", T0 + timedelta(days=1)) == []


def test_figures_from_an_evaluation_log():
    log = EvaluationLog("twin-x", "mock", "twin")
    for step in range(0, 3 * 60):                             # 09:00-12:00 Monday, two rooms
        at = (T0 + timedelta(minutes=step + 1)).isoformat()   # the end of the step
        occupied = 30 <= step < 150
        log.rows[(step, "classroom-1")] = (at, 23.0 if step < 100 else 25.0, 800.0, 5.0, 20 if occupied else 0, 100.0)
        log.rows[(step, "office-1")] = (at, 21.0, 500.0, 3.0, 0, 10.0)
    rows = ReportingEvaluation.from_evaluation_log(log, {"classroom-1": RoomLimits(20.0, 24.0)})
    day = {r["room_id"]: r for r in rows if r["period_kind"] == "day"}
    week = {r["room_id"]: r for r in rows if r["period_kind"] == "week"}
    assert day["classroom-1"]["energy_kwh"] == 18.0 and day["office-1"]["energy_kwh"] == 1.8
    assert day["classroom-1"]["source"] == "evaluation_log"
    assert week["classroom-1"]["occupied_minutes"] == 120
    assert week["classroom-1"]["comfort_compliance"] == round(70 / 120, 4)   # 25 C from step 100 is outside
    assert week["classroom-1"]["air_quality_compliance"] == 1.0
    assert week["office-1"]["occupied_minutes"] == 0 and week["office-1"]["comfort_compliance"] is None

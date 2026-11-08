"""OccupancyEstimator: table rows -> predictor -> occupancy_estimates, without a database.

The repository is replaced by an in-memory fake with the same interface, and
the XGBoost model by a tiny random one (as in ml/tests), so the tests cover
the data plumbing and the step bookkeeping, not the model's accuracy.
"""

from __future__ import annotations

import tempfile
from datetime import timedelta

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import occupancy as occ
from app.services.occupancy import (
    OccupancyEstimator,
    OccupancyLoop,
    StepInputs,
    assemble_readings,
    empty_readings,
)

T0 = pd.Timestamp("2026-11-09T09:00:00+03:00")
ROOMS = ("classroom-1", "office-1")


def telemetry_rows(minutes, rooms=ROOMS, start=T0):
    rows = []
    for m in range(minutes):
        for room in rooms:
            at = start + pd.Timedelta(minutes=m)
            for q, v in (("temperature_c", 21.0), ("relative_humidity_pct", 40.0),
                         ("co2_ppm", 420.0 + 5 * m), ("pm25_ugm3", 8.0)):
                rows.append((room, at, q, v))
    return pd.DataFrame(rows, columns=["room_id", "simulated_at", "quantity", "value"])


def actuator_rows(minutes, rooms=ROOMS, start=T0):
    rows = []
    for m in range(minutes):
        for room in rooms:
            at = start + pd.Timedelta(minutes=m)
            rows += [(room, at, "ac", "on"), (room, at, "purifier", "standby")]
            if room.startswith("classroom"):
                rows.append((room, at, "ventilation", "standby"))
    return pd.DataFrame(rows, columns=["room_id", "simulated_at", "kind", "state"])


TIMETABLE = pd.DataFrame({"room_id": ["classroom-1"], "starts_at": [T0 + pd.Timedelta(minutes=80)],
                          "ends_at": [T0 + pd.Timedelta(minutes=190)], "enrolment": [30]})
CARDS = pd.DataFrame({"simulated_at": [T0 + pd.Timedelta(minutes=20)] * 3 + [T0 + pd.Timedelta(minutes=5)],
                      "role": ["student"] * 3 + ["professor"], "pseudonym": ["s1", "s2", "s3", "p1"]})


# --- assemble_readings -----------------------------------------------------------


def test_assemble_readings_pivots_and_merges_states():
    windows = pd.DataFrame([("office-1", T0 - pd.Timedelta(hours=2), "open"),
                            ("classroom-1", T0 + pd.Timedelta(seconds=90), "open"),
                            ("classroom-1", T0 + pd.Timedelta(seconds=110), "closed")],
                           columns=["room_id", "simulated_at", "state"])
    readings = assemble_readings(telemetry_rows(3), actuator_rows(3), windows)

    assert list(readings.columns) == occ.READING_COLUMNS
    assert len(readings) == 6
    classroom = readings[readings["room_id"] == "classroom-1"].set_index("simulated_at")
    office = readings[readings["room_id"] == "office-1"].set_index("simulated_at")
    assert classroom["co2_ppm"].tolist() == [420.0, 425.0, 430.0]
    assert classroom["ac_on"].all() and not classroom["vent_on"].any() and not classroom["purifier_on"].any()
    # Window: office opened long before the window, classroom opened and closed inside minute 1.
    assert office["window_open"].all()
    assert classroom["window_open"].tolist() == [False, False, False]
    assert str(readings["simulated_at"].dt.tz) == "Europe/Istanbul"
    for col in occ.STATE_FLAGS:
        assert readings[col].dtype == bool


def test_assemble_readings_without_states_and_without_telemetry():
    none = pd.DataFrame(columns=["room_id", "simulated_at", "kind", "state"])
    no_windows = pd.DataFrame(columns=["room_id", "simulated_at", "state"])
    readings = assemble_readings(telemetry_rows(2), none, no_windows)
    assert len(readings) == 4
    assert not readings[occ.STATE_FLAGS].any().any()

    empty = assemble_readings(telemetry_rows(0), none, no_windows)
    assert empty.empty and list(empty.columns) == occ.READING_COLUMNS


def test_assemble_readings_drops_minutes_missing_a_quantity():
    tele = telemetry_rows(2)
    tele = tele[~((tele["quantity"] == "co2_ppm") & (tele["simulated_at"] == T0))]
    readings = assemble_readings(tele, actuator_rows(2), pd.DataFrame(columns=["room_id", "simulated_at", "state"]))
    assert readings["simulated_at"].eq(T0).sum() == 0
    assert len(readings) == 2


# --- fakes --------------------------------------------------------------------


class FakeRepository:
    """In-memory stand-in for OccupancyRepository with one run."""

    def __init__(self, run_id="run-a", scenario_id="mock", minutes=60, state="running"):
        self.run_id, self.scenario_id, self.state = run_id, scenario_id, state
        self.telemetry = telemetry_rows(minutes)
        self.actuators = actuator_rows(minutes)
        self.windows = pd.DataFrame(columns=["room_id", "simulated_at", "state"])
        self.estimates: list[dict] = []
        self.loaded: list[int] = []

    def active_runs(self):
        return [(self.run_id, self.scenario_id)] if self.state == "running" else []

    def latest_step(self, run_id):
        return int((self.telemetry["simulated_at"].max() - T0).total_seconds() // 60) if len(self.telemetry) else None

    def last_estimated_step(self, run_id):
        steps = [e["step"] for e in self.estimates if e["run_id"] == run_id]
        return max(steps) if steps else None

    def load_inputs(self, run_id, scenario_id, step):
        self.loaded.append(step)
        end = T0 + pd.Timedelta(minutes=step)
        if not (self.telemetry["simulated_at"] == end).any():
            return StepInputs(run_id, scenario_id, step, empty_readings(), TIMETABLE, CARDS, {})
        start = end - timedelta(minutes=45)
        tele = self.telemetry[(self.telemetry["simulated_at"] > start) & (self.telemetry["simulated_at"] <= end)]
        act = self.actuators[(self.actuators["simulated_at"] > start) & (self.actuators["simulated_at"] <= end)]
        return StepInputs(run_id, scenario_id, step, assemble_readings(tele, act, self.windows),
                          TIMETABLE, CARDS, {"p1": "office-1"})

    def write_estimates(self, run_id, step, rows):
        for r in rows:
            self.estimates.append({"run_id": run_id, "room_id": r["room_id"], "step": step,
                                   "made_at": pd.Timestamp(r["simulated_at"]), "headcount": r["headcount"],
                                   "state": r["occupancy_state"], "forecast_headcounts": r["forecast"],
                                   "low_confidence": False})
        return len(rows)

    def latest_estimates(self, run_id):
        latest = {}
        for e in self.estimates:
            if e["run_id"] == run_id and (e["room_id"] not in latest or e["step"] > latest[e["room_id"]]["step"]):
                latest[e["room_id"]] = e
        return [dict(latest[r]) for r in sorted(latest)]

    def latest_run(self):
        return self.run_id if self.state == "running" else None


@pytest.fixture(scope="module")
def predictor():
    xgb = pytest.importorskip("xgboost")
    from ml.predictor import OccupancyPredictor
    from ml.preprocessing.features import FEATURES

    rng = np.random.default_rng(0)
    model = xgb.train({"max_depth": 2}, xgb.DMatrix(rng.random((50, len(FEATURES))), label=rng.random(50) * 10,
                                                   feature_names=FEATURES), num_boost_round=3)
    with tempfile.TemporaryDirectory() as tmp:
        model.save_model(f"{tmp}/m.json")
        yield OccupancyPredictor(f"{tmp}/m.json")


# --- estimator ------------------------------------------------------------------


def test_estimate_step_writes_one_row_per_room(predictor):
    repo = FakeRepository(minutes=60)
    estimator = OccupancyEstimator(repo, predictor)
    rows = estimator.estimate_step("run-a", "mock", step=59)

    assert {r["room_id"] for r in rows} == set(ROOMS)
    assert len(repo.estimates) == 2
    for e in repo.estimates:
        assert e["step"] == 59
        assert e["made_at"] == T0 + pd.Timedelta(minutes=59)
        assert len(e["forecast_headcounts"]) == occ.FORECAST_MINUTES
        assert e["state"] in ("occupied", "unoccupied")
        assert e["headcount"] >= 0
    # UR-OC-10: 80 min after T0 a class starts; at 09:59 it is 21 min away, so the forecast
    # for 10:20 onwards is the Expected Headcount round(30 x 0.8) = 24.
    classroom = next(e for e in repo.estimates if e["room_id"] == "classroom-1")
    assert classroom["forecast_headcounts"][25] == 24


def test_estimate_step_without_card_reads_or_classes(predictor):
    """Early in a run there may be no card read and no class yet; empty inputs must not break the merge."""
    repo = FakeRepository(minutes=60)
    empty_tt = pd.DataFrame(columns=["room_id", "starts_at", "ends_at", "enrolment"])
    empty_cards = pd.DataFrame(columns=["simulated_at", "role", "pseudonym"])
    original = repo.load_inputs

    def load_inputs(run_id, scenario_id, step):
        inp = original(run_id, scenario_id, step)
        return StepInputs(run_id, scenario_id, step, inp.readings, empty_tt, empty_cards, {})

    repo.load_inputs = load_inputs
    rows = OccupancyEstimator(repo, predictor).estimate_step("run-a", "mock", 59)
    assert {r["room_id"] for r in rows} == set(ROOMS)
    assert all(len(r["forecast"]) == 60 for r in rows)


def test_estimate_step_without_enough_history_writes_nothing(predictor):
    repo = FakeRepository(minutes=60)
    estimator = OccupancyEstimator(repo, predictor)
    assert estimator.estimate_step("run-a", "mock", step=10) == []      # < 30 min of readings
    assert estimator.estimate_step("run-a", "mock", step=500) == []     # no telemetry at that step
    assert repo.estimates == []


def test_estimate_pending_starts_at_newest_step_and_follows(predictor):
    repo = FakeRepository(minutes=60)
    estimator = OccupancyEstimator(repo, predictor, backlog_steps=5)

    assert estimator.estimate_pending() == {"run-a": 59}       # first sight: newest step, not step 0
    assert estimator.estimate_pending() == {}                  # nothing new yet
    assert repo.loaded == [59]

    repo.telemetry = pd.concat([repo.telemetry, telemetry_rows(2, start=T0 + pd.Timedelta(minutes=60))])
    repo.actuators = pd.concat([repo.actuators, actuator_rows(2, start=T0 + pd.Timedelta(minutes=60))])
    assert estimator.estimate_pending() == {"run-a": 60}       # one step per call ...
    assert estimator.estimate_pending() == {"run-a": 61}       # ... so every step gets an estimate
    assert sorted({e["step"] for e in repo.estimates}) == [59, 60, 61]


def test_estimate_pending_skips_ahead_when_far_behind(predictor):
    repo = FakeRepository(minutes=60)
    estimator = OccupancyEstimator(repo, predictor, backlog_steps=5)
    estimator.estimate_pending()
    repo.telemetry = pd.concat([repo.telemetry, telemetry_rows(30, start=T0 + pd.Timedelta(minutes=60))])
    repo.actuators = pd.concat([repo.actuators, actuator_rows(30, start=T0 + pd.Timedelta(minutes=60))])
    assert estimator.estimate_pending() == {"run-a": 89}       # the past is not re-estimated


def test_estimate_pending_resumes_after_last_estimate(predictor):
    repo = FakeRepository(minutes=60)
    repo.estimates.append({"run_id": "run-a", "room_id": "office-1", "step": 57, "made_at": T0,
                           "headcount": 0, "state": "unoccupied", "forecast_headcounts": [0] * 60,
                           "low_confidence": False})
    estimator = OccupancyEstimator(repo, predictor, backlog_steps=5)
    assert estimator.estimate_pending() == {"run-a": 58}


def test_estimate_pending_ignores_runs_that_are_not_running(predictor):
    repo = FakeRepository(minutes=60, state="finished")
    assert OccupancyEstimator(repo, predictor).estimate_pending() == {}


def test_estimate_pending_survives_a_failing_step(predictor, monkeypatch):
    repo = FakeRepository(minutes=60)
    estimator = OccupancyEstimator(repo, predictor)
    monkeypatch.setattr(estimator, "estimate_step", lambda *a: (_ for _ in ()).throw(RuntimeError("boom")))
    assert estimator.estimate_pending() == {}
    assert estimator._next_step["run-a"] == 60                 # the step is not retried forever


def test_loop_runs_until_stopped(predictor):
    repo = FakeRepository(minutes=60)
    loop = OccupancyLoop(OccupancyEstimator(repo, predictor), poll_seconds=0.05)
    loop.start()
    deadline = pd.Timestamp.now() + pd.Timedelta(seconds=5)
    while not repo.estimates and pd.Timestamp.now() < deadline:
        pass
    loop.stop()
    assert {e["step"] for e in repo.estimates} == {59}


# --- API ------------------------------------------------------------------------


def test_occupancy_endpoint(predictor):
    repo = FakeRepository(minutes=60)
    OccupancyEstimator(repo, predictor).estimate_step("run-a", "mock", 59)
    app.state.occupancy_repository = repo
    try:
        client = TestClient(app)
        body = client.get("/api/occupancy").json()
        assert body["run_id"] == "run-a"
        assert [r["room_id"] for r in body["rooms"]] == ["classroom-1", "office-1"]
        assert len(body["rooms"][0]["forecast_headcounts"]) == 60
        assert body["rooms"][0]["made_at"].startswith("2026-11-09T09:59:00")

        assert client.get("/api/occupancy", params={"run_id": "run-a"}).status_code == 200
        assert client.get("/api/occupancy", params={"run_id": "other"}).status_code == 404
        repo.state = "finished"
        assert client.get("/api/occupancy").status_code == 404
    finally:
        del app.state.occupancy_repository

"""GET /api/runs/compare (UR-UX-06, IF-12) on Evaluation Logs written by the simulator's own writer.

A baseline log follows the Manual Behaviour Model; the "twin" log keeps every
device in Standby, so it uses no energy and the rooms grow cold. The logs cover
the first hours of mock-w46 (Monday morning, classes from 09:00).
"""

from __future__ import annotations
import dataclasses
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "simulator"))

from generators.evaluation_log import EvaluationLog  # noqa: E402  (simulator package)
from models import floor  # noqa: E402
from models.baseline import manual_device_states  # noqa: E402
from models.hvac import DeviceStates  # noqa: E402
from scenarios.loader import load_scenario  # noqa: E402

from app.main import app  # noqa: E402
from app.twin import compare as evaluation  # noqa: E402
from app.twin.control import RoomLimits  # noqa: E402

STEPS = 720       # Monday 00:00-12:00
SCENARIO = load_scenario("mock-w46", REPO / "data")
STANDBY = DeviceStates(ac_on=False, ac_setpoint_c=22.0, vent_on=False, purifier_on=False)


def write_log(data_dir: Path, run_id: str, run_type: str, steps: int = STEPS) -> Path:
    path = evaluation.log_path(data_dir, run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    if run_type == "baseline":
        def devices(_room, params, start):
            return manual_device_states(start, params.has_ventilation)
    else:
        def devices(_room, _params, _start):
            return STANDBY
    with EvaluationLog(path, run_id, SCENARIO, run_type=run_type) as log:
        for step, at, results in floor.run_steps(SCENARIO, devices, steps):
            for room, result in results.items():
                log.write(step, at, room, result)
    return path


@pytest.fixture(scope="module")
def logs(tmp_path_factory):
    data = tmp_path_factory.mktemp("data")
    write_log(data, "twin-a", "twin")
    write_log(data, "base-a", "baseline")
    write_log(data, "twin-short", "twin", steps=300)
    return data


def read(data, run_id):
    return evaluation.read_log(evaluation.log_path(data, run_id))


def test_twin_against_baseline(logs):
    result = evaluation.compare(read(logs, "twin-a"), read(logs, "base-a"), {})
    assert result["steps_compared"] == STEPS
    assert result["simulated_from"] == "2026-11-09T00:00:00+03:00"
    assert result["simulated_to"] == "2026-11-09T12:00:00+03:00"
    energy = result["energy_kwh"]
    assert energy["twin"] == 0 and energy["baseline"] > 0 and energy["saving_pct"] == 100.0
    rooms = {r["room_id"]: r for r in result["rooms"]}
    assert list(rooms)[:2] == ["head-office", "office-1"] and list(rooms)[-1] == "classroom-2"
    classroom = rooms["classroom-1"]
    assert classroom["occupied_minutes"] > 0
    # Without the AC the room stays cold during the morning classes; the baseline heats it.
    assert classroom["comfort_compliance_pct"]["twin"] < classroom["comfort_compliance_pct"]["baseline"]
    for room in rooms.values():
        if room["occupied_minutes"] == 0:
            assert room["comfort_compliance_pct"] == {"twin": None, "baseline": None}


def test_a_short_twin_run_is_compared_over_its_own_steps(logs):
    result = evaluation.compare(read(logs, "twin-short"), read(logs, "base-a"), {})
    assert result["steps_compared"] == 300
    assert result["simulated_to"] == "2026-11-09T05:00:00+03:00"


def test_limits_decide_compliance(logs):
    wide = {room: RoomLimits(comfort_min_c=-50, comfort_max_c=60) for room in SCENARIO.room_ids}
    result = evaluation.compare(read(logs, "twin-a"), read(logs, "base-a"), wide)
    for room in result["rooms"]:
        if room["occupied_minutes"]:
            assert room["comfort_compliance_pct"]["twin"] == 100.0


def test_wrong_logs_are_refused(logs, tmp_path):
    with pytest.raises(evaluation.LogInvalid):
        evaluation.compare(read(logs, "base-a"), read(logs, "base-a"), {})       # not a twin run
    with pytest.raises(evaluation.LogMissing):
        read(logs, "nobody")
    with pytest.raises(evaluation.LogMissing):
        evaluation.log_path(logs, "../secret")                                   # no path tricks
    broken = evaluation.log_path(tmp_path, "twin-cut")
    broken.parent.mkdir(parents=True)
    text = evaluation.log_path(logs, "twin-short").read_text(encoding="utf-8").replace(
        "# run_id: twin-short", "# run_id: twin-cut")
    broken.write_text(text[: text.rindex("\n", 0, len(text) - 1) + 30], encoding="utf-8")   # cut last line
    assert len(read(tmp_path, "twin-cut").rows) == 300 * len(SCENARIO.room_ids) - 1

def test_logs_of_another_scenario_or_seed_are_not_compared(logs):
    twin, baseline = read(logs, "twin-a"), read(logs, "base-a")
    assert twin.seed == baseline.seed == SCENARIO.seed
    with pytest.raises(evaluation.LogInvalid, match="scenarios"):
        evaluation.compare(twin, dataclasses.replace(baseline, scenario_id="another-week"), {})
    with pytest.raises(evaluation.LogInvalid, match="seeds"):
        evaluation.compare(twin, dataclasses.replace(baseline, seed=SCENARIO.seed + 1), {})
    with pytest.raises(evaluation.LogInvalid, match="twin run"):
        evaluation.compare(dataclasses.replace(twin, run_type="baseline"), baseline, {})
    with pytest.raises(evaluation.LogInvalid, match="twin run"):
        evaluation.compare(twin, dataclasses.replace(baseline, run_type="twin"), {})


def copy_log(logs, tmp_path, source, target, *replacements):
    """A copy of a log under another name, with some text replaced (header lines, usually)."""
    text = evaluation.log_path(logs, source).read_text(encoding="utf-8")
    for old, new in replacements:
        assert old in text
        text = text.replace(old, new)
    path = evaluation.log_path(tmp_path, target)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_a_log_must_belong_to_the_run_it_is_read_for(logs, tmp_path):
    copy_log(logs, tmp_path, "twin-a", "twin-copy")                    # header still says run twin-a
    with pytest.raises(evaluation.LogInvalid, match="belongs to run 'twin-a'"):
        read(tmp_path, "twin-copy")
    copy_log(logs, tmp_path, "twin-a", "twin-noseed", (f"# seed: {SCENARIO.seed}\n", ""),
             ("# run_id: twin-a", "# run_id: twin-noseed"))
    with pytest.raises(evaluation.LogInvalid, match="seed"):
        read(tmp_path, "twin-noseed")
    copy_log(logs, tmp_path, "twin-a", "twin-badseed", (f"# seed: {SCENARIO.seed}", "# seed: abc"),
             ("# run_id: twin-a", "# run_id: twin-badseed"))
    with pytest.raises(evaluation.LogInvalid, match="not a number"):
        read(tmp_path, "twin-badseed")


class Store:
    def __init__(self, runs):
        self.runs = runs

    def run(self, run_id):
        return self.runs.get(run_id)

    def run_limits(self, run_id):
        return {}

    def seen_steps(self, run_id):
        return set()


def test_compare_api(logs, monkeypatch):
    runs = {"twin-a": {"run_type": "twin", "state": "finished"},
            "base-a": {"run_type": "baseline", "state": "finished"},
            "twin-live": {"run_type": "twin", "state": "running"}}
    monkeypatch.setattr(app.state, "twin", None, raising=False)
    monkeypatch.setattr(app.state, "store", Store(runs), raising=False)
    monkeypatch.setattr("app.main.SCENARIO_DATA_DIR", str(logs))
    client = TestClient(app)

    ok = client.get("/api/runs/compare", params={"twin": "twin-a", "baseline": "base-a"})
    assert ok.status_code == 200 and ok.json()["energy_kwh"]["saving_pct"] == 100.0
    assert client.get("/api/runs/compare", params={"twin": "base-a", "baseline": "twin-a"}).status_code == 422
    assert client.get("/api/runs/compare", params={"twin": "twin-live", "baseline": "base-a"}).status_code == 409
    assert client.get("/api/runs/compare", params={"twin": "nobody", "baseline": "base-a"}).status_code == 404
    runs["twin-gone"] = {"run_type": "twin", "state": "finished"}                 # finished, but no log here
    assert client.get("/api/runs/compare", params={"twin": "twin-gone", "baseline": "base-a"}).status_code == 404

def test_compare_api_refuses_logs_that_do_not_match(logs, tmp_path, monkeypatch):
    for name in ("twin-a", "base-a"):                       # own data folder: the shared one stays as it is
        copy_log(logs, tmp_path, name, name)
    copy_log(logs, tmp_path, "twin-a", "twin-seed", (f"# seed: {SCENARIO.seed}", f"# seed: {SCENARIO.seed + 1}"),
             ("# run_id: twin-a", "# run_id: twin-seed"))
    copy_log(logs, tmp_path, "twin-a", "twin-week", ("# scenario_id: mock-w46", "# scenario_id: mock-w47"),
             ("# run_id: twin-a", "# run_id: twin-week"))
    copy_log(logs, tmp_path, "twin-a", "twin-copy")         # a copy of twin-a under another name
    runs = {name: {"run_type": "twin", "state": "finished"} for name in ("twin-a", "twin-seed", "twin-week", "twin-copy")}
    runs["base-a"] = {"run_type": "baseline", "state": "finished"}
    monkeypatch.setattr(app.state, "twin", None, raising=False)
    monkeypatch.setattr(app.state, "store", Store(runs), raising=False)
    monkeypatch.setattr("app.main.SCENARIO_DATA_DIR", str(tmp_path))
    client = TestClient(app)

    assert client.get("/api/runs/compare", params={"twin": "twin-a", "baseline": "base-a"}).status_code == 200
    for twin, reason in (("twin-seed", "seeds"), ("twin-week", "scenarios"), ("twin-copy", "belongs to run")):
        answer = client.get("/api/runs/compare", params={"twin": twin, "baseline": "base-a"})
        assert answer.status_code == 422 and reason in answer.json()["detail"], twin


def test_a_run_keeps_the_limits_it_started_with():
    from datetime import datetime

    from sqlalchemy import text

    from app.db import SessionLocal
    from app.twin.store import TwinStore
    try:
        with SessionLocal() as s:
            s.execute(text("SELECT settings_snapshot FROM runs LIMIT 1"))
    except Exception as exc:  # no database, or not migrated
        pytest.skip(f"no migrated PostgreSQL: {exc}")
    store = TwinStore(SessionLocal)
    files = store.ensure_scenario("mock-w46", REPO / "data")
    run_id = f"test-compare-{datetime.now().strftime('%H%M%S%f')}"
    store.create_run(run_id, f"r-{run_id}", files, "twin", 600)
    try:
        limits = store.run_limits(run_id)
        current = {r["room_id"]: r for r in store.settings()["rooms"]}
        assert set(limits) == set(current)
        assert limits["classroom-1"].comfort_min_c == current["classroom-1"]["comfort_min_c"]
        assert store.seen_steps(run_id) == set()            # nothing received yet
    finally:
        with SessionLocal() as s:
            s.execute(text("DELETE FROM runs WHERE id = :r"), {"r": run_id})
            s.commit()


def test_minutes_the_twin_did_not_see_are_left_out(logs):
    seen = set(range(0, 300)) | set(range(600, STEPS))        # 05:00-10:00 skipped by a fast-forward
    result = evaluation.compare(read(logs, "twin-a"), read(logs, "base-a"), {}, seen)
    assert (result["steps_compared"], result["steps_skipped"]) == (STEPS - 300, 300)
    everything = evaluation.compare(read(logs, "twin-a"), read(logs, "base-a"), {}, set())
    assert (everything["steps_compared"], everything["steps_skipped"]) == (STEPS, 0)

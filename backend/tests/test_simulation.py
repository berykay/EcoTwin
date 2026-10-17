import copy
import math

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import twin_model

# The lifespan is not started (TestClient is not used as a context manager), so
# no database or MQTT is touched; the simulation endpoints need neither.
client = TestClient(app)


def request(**overrides):
    body = {
        "room_id": "classroom-1",
        "minutes": 60,
        "start": {"co2_ppm": 1100.0, "temperature_c": 22.0},
        "baseline": {
            "people": 24,
            "ventilation_on": False,
            "window_open": False,
            "outdoor_temperature_c": 12.0,
            "heating_w": 2460.0,
        },
        "changes": [],
    }
    body.update(overrides)
    return body


def post(body):
    return client.post("/api/simulation/forecast", json=body)


def test_defaults_shape():
    data = client.get("/api/simulation/defaults").json()
    assert data["model"] == "twin-single-zone-v1"
    assert data["rooms"] == ["classroom-1"]
    assert data["inputs"] == {
        "people": 24,
        "ventilation_on": False,
        "window_open": False,
        "outdoor_temperature_c": 12.0,
        "heating_w": 2460.0,
    }
    assert data["bounds"]["minutes"] == [5, 240]
    assert data["parameters"]["window_ach"] == 3.0
    assert data["limits"] == {
        "co2_compliance_ppm": 1000,
        "co2_alert_ppm": 1200,
        "comfort_min_c": 20,
        "comfort_max_c": 24,
    }


def test_response_shape_point_count_and_start():
    data = post(request()).json()
    assert data["model"] == "twin-single-zone-v1"
    assert data["room_id"] == "classroom-1"
    assert data["minutes"] == 60
    for key in ("baseline", "variant"):
        points = data[key]["points"]
        assert len(points) == 61
        assert [p["minute"] for p in points] == list(range(61))
        assert points[0] == {"minute": 0, "co2_ppm": 1100.0, "temperature_c": 22.0}
        assert set(data[key]["summary"]) == {
            "max_co2_ppm",
            "end_co2_ppm",
            "minutes_above_co2_compliance",
            "minutes_above_co2_alert",
            "min_temperature_c",
            "max_temperature_c",
            "end_temperature_c",
            "minutes_outside_comfort",
        }


def test_deterministic():
    body = request(changes=[{"from_minute": 5, "to_minute": 40, "window_open": True}])
    assert post(body).json() == post(copy.deepcopy(body)).json()


def test_empty_changes_variant_equals_baseline():
    data = post(request()).json()
    assert data["variant"] == data["baseline"]


def test_window_and_ventilation_lower_co2():
    window = post(request(changes=[{"from_minute": 0, "to_minute": 60, "window_open": True}])).json()
    fan = post(request(changes=[{"from_minute": 0, "to_minute": 60, "ventilation_on": True}])).json()
    base = window["baseline"]["summary"]["end_co2_ppm"]
    assert window["variant"]["summary"]["end_co2_ppm"] < base
    assert fan["variant"]["summary"]["end_co2_ppm"] < base
    # Window air has no heat recovery, so the room ends colder.
    assert (
        window["variant"]["summary"]["end_temperature_c"]
        < window["baseline"]["summary"]["end_temperature_c"]
    )


def test_more_people_raise_co2():
    data = post(request(changes=[{"from_minute": 0, "to_minute": 60, "people": 40}])).json()
    assert data["variant"]["summary"]["end_co2_ppm"] > data["baseline"]["summary"]["end_co2_ppm"]


def test_later_change_wins_and_range_is_half_open():
    changes = [
        {"from_minute": 0, "to_minute": 10, "people": 0},
        {"from_minute": 5, "to_minute": 10, "people": 40},
    ]
    inputs = twin_model.Inputs()
    assert twin_model._inputs_at(4, inputs, changes).people == 0
    assert twin_model._inputs_at(5, inputs, changes).people == 40
    assert twin_model._inputs_at(9, inputs, changes).people == 40
    assert twin_model._inputs_at(10, inputs, changes).people == 24


def test_summary_counts_hand_checkable():
    # No people, no heating, outdoor == indoor: temperature stays 22 and CO2
    # only decays toward 420 ppm with tau = 1 / 0.5 h = 7200 s.
    body = request(
        minutes=5,
        start={"co2_ppm": 1500.0, "temperature_c": 22.0},
        baseline={
            "people": 0,
            "ventilation_on": False,
            "window_open": False,
            "outdoor_temperature_c": 22.0,
            "heating_w": 0.0,
        },
    )
    summary = post(body).json()["baseline"]["summary"]
    expected = [round(420 + 1080 * math.exp(-60.0 * m / 7200.0), 1) for m in range(1, 6)]
    assert all(v > 1200 for v in expected)
    assert summary["max_co2_ppm"] == expected[0]
    assert summary["end_co2_ppm"] == expected[-1]
    assert summary["minutes_above_co2_compliance"] == 5
    assert summary["minutes_above_co2_alert"] == 5
    assert summary["minutes_outside_comfort"] == 0
    assert summary["min_temperature_c"] == summary["max_temperature_c"] == 22.0


def test_comfort_minutes_count_only_minutes_one_to_n():
    body = request(
        minutes=240,
        baseline={
            "people": 0,
            "ventilation_on": False,
            "window_open": False,
            "outdoor_temperature_c": -10.0,
            "heating_w": 0.0,
        },
    )
    data = post(body).json()["baseline"]
    below = [p for p in data["points"][1:] if p["temperature_c"] < 20]
    assert data["summary"]["minutes_outside_comfort"] == len(below) > 0
    assert data["summary"]["min_temperature_c"] == data["summary"]["end_temperature_c"] < 20.0


def test_minute_stepping_matches_closed_form():
    params = twin_model.DEFAULT_PARAMETERS
    inputs = twin_model.Inputs(
        people=30, ventilation_on=True, window_open=True, outdoor_temperature_c=5.0, heating_w=3000.0
    )
    n = 90
    eq = twin_model.equilibrium(params, inputs)
    co2, temperature = 900.0, 21.0
    for _ in range(n):
        co2, temperature = twin_model.step(params, co2, temperature, inputs)
    t = 60.0 * n
    assert co2 == pytest.approx(
        eq.co2_ppm + (900.0 - eq.co2_ppm) * math.exp(-t / eq.co2_time_constant_s)
    )
    assert temperature == pytest.approx(
        eq.temperature_c + (21.0 - eq.temperature_c) * math.exp(-t / eq.temperature_time_constant_s)
    )


def test_integer_numbers_are_accepted():
    body = request()
    body["start"] = {"co2_ppm": 1100, "temperature_c": 22}
    body["baseline"]["outdoor_temperature_c"] = 12
    body["baseline"]["heating_w"] = 2460
    assert post(body).status_code == 200


def bad(mutator):
    body = request()
    mutator(body)
    return body


def with_changes(changes):
    return bad(lambda b: b.update(changes=changes))


@pytest.mark.parametrize(
    "body",
    [
        with_changes([{"from_minute": 30, "to_minute": 30, "people": 5}]),
        with_changes([{"from_minute": 40, "to_minute": 30, "people": 5}]),
        with_changes([{"from_minute": 0, "to_minute": 61, "people": 5}]),
        with_changes([{"from_minute": -1, "to_minute": 10, "people": 5}]),
        with_changes([{"from_minute": 0, "to_minute": 10}]),
        with_changes([{"from_minute": 0, "to_minute": 10, "people": None}]),
        with_changes([{"from_minute": 0, "to_minute": 10, "bogus": 1}]),
        with_changes([{"from_minute": 0, "to_minute": 10, "window_open": 1}]),
        with_changes([{"from_minute": 0, "to_minute": 10, "people": 41}]),
        with_changes([{"from_minute": 0, "to_minute": 1, "people": 1}] * 21),
        bad(lambda b: b.update(extra_field=1)),
        bad(lambda b: b["baseline"].update(unknown=1)),
        bad(lambda b: b["baseline"].update(people=41)),
        bad(lambda b: b["baseline"].update(people=-1)),
        bad(lambda b: b["baseline"].update(heating_w=10001)),
        bad(lambda b: b["baseline"].update(outdoor_temperature_c=46)),
        bad(lambda b: b["baseline"].update(window_open=1)),
        bad(lambda b: b["baseline"].update(people=True)),
        bad(lambda b: b["baseline"].pop("heating_w")),
        bad(lambda b: b["start"].update(co2_ppm=349)),
        bad(lambda b: b["start"].update(temperature_c=61)),
        bad(lambda b: b.update(minutes=4)),
        bad(lambda b: b.update(minutes=241)),
        bad(lambda b: b.update(room_id="demo-room")),
    ],
)
def test_invalid_requests_return_422(body):
    assert post(body).status_code == 422


def test_boundary_values_accepted():
    body = request(minutes=5, changes=[{"from_minute": 0, "to_minute": 5, "people": 0}] * 20)
    body["baseline"].update(people=40, heating_w=0, outdoor_temperature_c=-20)
    body["start"] = {"co2_ppm": 5000, "temperature_c": -20}
    assert post(body).status_code == 200

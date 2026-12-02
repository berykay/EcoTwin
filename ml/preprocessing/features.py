"""Occupancy features built only from inputs EcoTwin also has live.

Inputs (pandas DataFrames, column names match the planned database tables):

- readings:  room_id, simulated_at, temperature_c, relative_humidity_pct, co2_ppm,
             pm25_ugm3, window_open, ac_on, vent_on, purifier_on   (one row per Room per minute)
- timetable: room_id, starts_at, ends_at, enrolment
- card_reads: simulated_at, role ("student"/"professor"), pseudonym
- office_assignment: {pseudonym: office room_id}

The Ground-Truth Headcount is never an input; it is only the training label.
One row of features describes a Room at observation time t and a target time
t + horizon: sensor features come from t, timetable features from t + horizon,
card reads up to t (UR-OC-05, UR-OC-06).
"""

import numpy as np
import pandas as pd

ATTENDANCE_RATE = 0.8                      # URD: Expected Headcount = round(enrolment x rate)
CAPACITY = {"classroom": 40, "office": 3, "head-office": 5}
QUANTITIES = ["temperature_c", "relative_humidity_pct", "co2_ppm", "pm25_ugm3"]
STATES = ["window_open", "ac_on", "vent_on", "purifier_on"]
LAGS = [1, 5, 10, 15]                      # minutes; the first 15 min of a history have no features
CAP_MIN = 240                              # cap for "minutes since/until" features

FEATURES = (
    ["is_classroom", "is_head_office", "horizon", "minute_of_day", "weekday"]
    + QUANTITIES + STATES
    + [f"co2_diff_{lag}" for lag in LAGS] + ["co2_mean_15", "temp_diff_10", "rh_diff_10"]
    + ["in_session", "expected_headcount", "min_since_start", "min_to_end",
       "min_to_next_start", "next_expected_headcount", "student_reads", "prof_reads_today",
       "min_since_prof_read"]
)


def room_kind(room_id):
    if room_id.startswith("classroom"):
        return "classroom"
    return "head-office" if room_id == "head-office" else "office"


def expected_headcount(enrolment, attendance_rate=ATTENDANCE_RATE):
    """URD: Enrolment x Attendance Rate, rounded to the nearest person. The rate comes from the
    Scenario (IF-07 ``attendance_rate``, UR-OC-10); ATTENDANCE_RATE is only the default."""
    return np.floor(np.asarray(enrolment, dtype=float) * attendance_rate + 0.5)


def sensor_features(readings):
    """Features at observation time t. Readings are put on a 1-min grid per Room."""
    df = readings.copy()
    df["simulated_at"] = pd.to_datetime(df["simulated_at"])
    for col in STATES:
        df[col] = df[col].astype(float)
    grid = (df.sort_values("simulated_at").set_index("simulated_at")
              .groupby("room_id")[QUANTITIES + STATES].resample("1min").last()
              .groupby(level=0).ffill().reset_index())
    g = grid.groupby("room_id")
    for lag in LAGS:
        grid[f"co2_diff_{lag}"] = grid["co2_ppm"] - g["co2_ppm"].shift(lag)
    grid["co2_mean_15"] = g["co2_ppm"].transform(lambda s: s.rolling(15).mean())
    grid["temp_diff_10"] = grid["temperature_c"] - g["temperature_c"].shift(10)
    grid["rh_diff_10"] = grid["relative_humidity_pct"] - g["relative_humidity_pct"].shift(10)
    return grid.dropna(subset=[f"co2_diff_{LAGS[-1]}", "co2_mean_15"]).reset_index(drop=True)


def _classes(timetable, attendance_rate=ATTENDANCE_RATE):
    tt = timetable.copy()
    tt["starts_at"] = pd.to_datetime(tt["starts_at"])
    tt["ends_at"] = pd.to_datetime(tt["ends_at"])
    tt = tt.sort_values("starts_at").reset_index(drop=True)
    tt["class_id"] = np.arange(len(tt))
    tt["expected"] = expected_headcount(tt["enrolment"], attendance_rate)
    return tt


def _student_reads(card_reads, tt):
    """UR-OC-06: a student read goes to the next class to start (5 min grace for latecomers)."""
    reads = card_reads[card_reads["role"] == "student"][["simulated_at"]].copy()
    reads["simulated_at"] = pd.to_datetime(reads["simulated_at"])
    reads["key"] = reads["simulated_at"] - pd.Timedelta(minutes=5)
    reads = pd.merge_asof(reads.sort_values("key"), tt[["starts_at", "class_id"]],
                          left_on="key", right_on="starts_at", direction="forward").dropna()
    reads = reads.sort_values("simulated_at")
    reads["student_reads"] = reads.groupby("class_id").cumcount() + 1
    return reads[["simulated_at", "class_id", "student_reads"]].astype({"class_id": int})


def _professor_reads(card_reads, office_assignment):
    """UR-OC-05: a professor read goes to that professor's Faculty Office."""
    reads = card_reads[card_reads["role"] == "professor"].copy()
    reads["room_id"] = reads["pseudonym"].map(office_assignment)
    reads = reads.dropna(subset=["room_id"])
    reads["simulated_at"] = pd.to_datetime(reads["simulated_at"])
    reads["day"] = reads["simulated_at"].dt.normalize()
    reads = reads.sort_values("simulated_at")
    reads["prof_reads_today"] = reads.groupby(["room_id", "day"]).cumcount() + 1
    return reads.rename(columns={"simulated_at": "read_at"})[["read_at", "room_id", "day", "prof_reads_today"]]


def target_features(base, horizon, timetable, card_reads, office_assignment,
                    attendance_rate=ATTENDANCE_RATE):
    """Add the features that depend on target time t + horizon. `base` is sensor_features();
    `horizon` is minutes, one number or one per row."""
    df = base.copy()
    df["horizon"] = horizon
    df["target_at"] = df["simulated_at"] + pd.to_timedelta(df["horizon"], unit="min")
    kind = df["room_id"].map(room_kind)
    df["is_classroom"] = (kind == "classroom").astype(float)
    df["is_head_office"] = (kind == "head-office").astype(float)
    df["minute_of_day"] = df["target_at"].dt.hour * 60 + df["target_at"].dt.minute
    df["weekday"] = df["target_at"].dt.day_of_week     # Monday = 0; .dt.weekday is deprecated in pandas 3
    df["_row"] = np.arange(len(df))
    df = df.sort_values("target_at")

    tt = _classes(timetable, attendance_rate)
    # Live inputs may be empty (no class, no card read yet) or carry another datetime
    # resolution; merge_asof needs identical key dtypes, so align them with the readings.
    unit = df["simulated_at"].dt.unit
    tt["starts_at"], tt["ends_at"] = tt["starts_at"].dt.as_unit(unit), tt["ends_at"].dt.as_unit(unit)
    tt["room_id"] = tt["room_id"].astype(df["room_id"].dtype)
    cls = tt[["room_id", "starts_at", "ends_at", "class_id", "expected"]]
    last = pd.merge_asof(df[["_row", "room_id", "target_at"]], cls, left_on="target_at",
                         right_on="starts_at", by="room_id", direction="backward")
    nxt = pd.merge_asof(df[["_row", "room_id", "target_at"]], cls, left_on="target_at",
                        right_on="starts_at", by="room_id", direction="forward",
                        allow_exact_matches=False)
    last, nxt = last.set_index("_row").loc[df["_row"]], nxt.set_index("_row").loc[df["_row"]]
    minutes = lambda delta: delta.dt.total_seconds().to_numpy() / 60
    in_session = (last["ends_at"] > last["target_at"]).fillna(False).to_numpy()
    df["in_session"] = in_session.astype(float)
    df["expected_headcount"] = np.where(in_session, last["expected"], 0.0)
    df["min_since_start"] = np.where(in_session, minutes(last["target_at"] - last["starts_at"]), -1.0)
    df["min_to_end"] = np.where(in_session, minutes(last["ends_at"] - last["target_at"]), -1.0)
    to_next = minutes(nxt["starts_at"] - nxt["target_at"])
    df["min_to_next_start"] = np.nan_to_num(np.minimum(to_next, CAP_MIN), nan=CAP_MIN)
    df["next_expected_headcount"] = np.where(to_next <= CAP_MIN, nxt["expected"], 0.0)

    # Student reads up to t for the class at the target time (in session, else the next one).
    df["class_id"] = np.where(in_session, last["class_id"], nxt["class_id"])
    df = df.sort_values("simulated_at")
    reads = _student_reads(card_reads, tt)
    reads["simulated_at"] = reads["simulated_at"].dt.as_unit(unit)
    has_class = df["class_id"].notna()
    counted = pd.merge_asof(df.loc[has_class, ["_row", "simulated_at", "class_id"]].astype({"class_id": int}),
                            reads, on="simulated_at", by="class_id", direction="backward")
    df["student_reads"] = df["_row"].map(counted.set_index("_row")["student_reads"]).fillna(0.0)

    prof = _professor_reads(card_reads, office_assignment)
    prof["read_at"], prof["day"] = prof["read_at"].dt.as_unit(unit), prof["day"].dt.as_unit(unit)
    prof["room_id"] = prof["room_id"].astype(df["room_id"].dtype)
    seen = pd.merge_asof(df[["_row", "simulated_at", "room_id"]], prof, left_on="simulated_at",
                         right_on="read_at", by="room_id", direction="backward").set_index("_row")
    seen = seen.loc[df["_row"]]
    today = (seen["day"] == seen["simulated_at"].dt.normalize()).to_numpy()
    df["prof_reads_today"] = np.where(today, seen["prof_reads_today"], 0.0)
    since = minutes(seen["simulated_at"] - seen["read_at"])
    df["min_since_prof_read"] = np.where(today, np.minimum(since, CAP_MIN * 3), -1.0)
    return df.sort_values("_row").drop(columns=["_row", "class_id"]).reset_index(drop=True)


def build_features(readings, timetable, card_reads, office_assignment, horizon=0,
                   attendance_rate=ATTENDANCE_RATE):
    """Feature frame for one horizon: keys (room_id, simulated_at, target_at) plus FEATURES."""
    base = sensor_features(readings)
    return target_features(base, horizon, timetable, card_reads, office_assignment, attendance_rate)

"""Extract synthetic CSVs, transform with pandas, and load SQLite reports."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
DB_PATH = PROJECT_ROOT / "data" / "processed" / "attendance.db"
SHIFT_CLAIM_INR = 500
SHIFT_CLAIM_HALF_DAY_ELIGIBLE = False


def read_sources() -> dict[str, pd.DataFrame]:
    names = ["employees", "shift_assignments", "vdi_sessions", "tap_events", "leave_records"]
    return {name: pd.read_csv(RAW_DIR / f"{name}.csv") for name in names}


def parse_ist(value: str) -> pd.Timestamp:
    return pd.Timestamp(value).tz_convert("Asia/Kolkata")


def union_duration_hours(intervals: list[tuple[pd.Timestamp, pd.Timestamp]]) -> float:
    if not intervals:
        return 0.0
    intervals.sort(key=lambda pair: pair[0])
    total = pd.Timedelta(0)
    current_start, current_end = intervals[0]
    for start, end in intervals[1:]:
        if start <= current_end:
            current_end = max(current_end, end)
        else:
            total += current_end - current_start
            current_start, current_end = start, end
    total += current_end - current_start
    return round(total.total_seconds() / 3600, 2)


def transform(sources: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    employees = sources["employees"].drop_duplicates("employee_id")
    shifts = sources["shift_assignments"].copy()
    shifts["work_date"] = pd.to_datetime(shifts["work_date"]).dt.date

    sessions = sources["vdi_sessions"].copy()
    if not sessions.empty:
        sessions["login"] = sessions["login_ts"].map(parse_ist)
        sessions["logout"] = sessions["logout_ts"].map(parse_ist)
        sessions = sessions[sessions["logout"] > sessions["login"]]

    taps = sources["tap_events"].copy()
    if not taps.empty:
        taps["event_time"] = taps["event_ts"].map(parse_ist)
        taps["work_date"] = taps["event_time"].map(lambda ts: ts.date())

    leaves = sources["leave_records"].copy()
    if not leaves.empty:
        leaves["leave_date"] = pd.to_datetime(leaves["leave_date"]).dt.date

    tap_lookup: dict[tuple[str, object], dict] = {}
    if not taps.empty:
        for (employee_id, work_date), group in taps.groupby(["employee_id", "work_date"]):
            in_times = group.loc[group["event_type"] == "TAP_IN", "event_time"]
            out_times = group.loc[group["event_type"] == "TAP_OUT", "event_time"]
            tap_lookup[(employee_id, work_date)] = {
                "first_tap_in": min(in_times) if not in_times.empty else pd.NaT,
                "last_tap_out": max(out_times) if not out_times.empty else pd.NaT,
            }

    session_groups = {
        key: group for key, group in sessions.groupby(["employee_id", sessions["login"].map(lambda ts: ts.date())])
    } if not sessions.empty else {}

    daily_rows: list[dict] = []
    leave_groups = {
        key: group for key, group in leaves.groupby(["employee_id", "leave_date"])
    } if not leaves.empty else {}

    for shift in shifts.to_dict("records"):
        employee_id = shift["employee_id"]
        work_date = shift["work_date"]
        shift_start = pd.Timestamp(f"{work_date} {shift['shift_start']}", tz="Asia/Kolkata")
        shift_end = pd.Timestamp(f"{work_date} {shift['shift_end']}", tz="Asia/Kolkata")
        group = session_groups.get((employee_id, work_date), pd.DataFrame())
        clipped: list[tuple[pd.Timestamp, pd.Timestamp]] = []
        raw_logins: list[pd.Timestamp] = []
        raw_logouts: list[pd.Timestamp] = []
        outside_shift = False

        if not group.empty:
            raw_logins = list(group["login"])
            raw_logouts = list(group["logout"])
            for row in group.itertuples(index=False):
                start = max(row.login, shift_start)
                end = min(row.logout, shift_end)
                outside_shift = outside_shift or row.login < shift_start or row.logout > shift_end
                if end > start:
                    clipped.append((start, end))

        vdi_hours = union_duration_hours(clipped)
        status = "PRESENT_FULL_DAY" if vdi_hours >= 6.5 else "PRESENT_HALF_DAY" if vdi_hours >= 4 else "ABSENT"
        leave_group = leave_groups.get((employee_id, work_date), pd.DataFrame())
        leave_statuses = sorted(set(leave_group["approval_status"].astype(str))) if not leave_group.empty else []
        leave_types = sorted(set(leave_group["leave_type"].astype(str))) if not leave_group.empty else []
        has_approved_leave = "APPROVED" in [value.upper() for value in leave_statuses]

        taps_for_day = tap_lookup.get((employee_id, work_date), {})
        first_login = min(raw_logins) if raw_logins else pd.NaT
        last_logout = max(raw_logouts) if raw_logouts else pd.NaT
        session_span = round((last_logout - first_login).total_seconds() / 3600, 2) if raw_logins else 0.0
        claim_eligible = shift["shift_code"] == "AFTERNOON" and (
            status == "PRESENT_FULL_DAY" or (SHIFT_CLAIM_HALF_DAY_ELIGIBLE and status == "PRESENT_HALF_DAY")
        )
        employee = employees.loc[employees["employee_id"] == employee_id].iloc[0]

        daily_rows.append({
            "employee_id": employee_id,
            "employee_name": employee["employee_name"],
            "employee_role": employee["role"],
            "people_manager_name": employee["people_manager_name"],
            "department": employee["department"],
            "work_date": work_date.isoformat(),
            "shift_code": shift["shift_code"],
            "shift_start": shift["shift_start"],
            "shift_end": shift["shift_end"],
            "break_hours": float(shift["break_hours"]),
            "first_vdi_login": first_login.isoformat() if raw_logins else None,
            "last_vdi_logout": last_logout.isoformat() if raw_logouts else None,
            "vdi_session_span_hours": session_span,
            "vdi_session_hours": vdi_hours,
            "first_tap_in": taps_for_day.get("first_tap_in").isoformat() if pd.notna(taps_for_day.get("first_tap_in", pd.NaT)) else None,
            "last_tap_out": taps_for_day.get("last_tap_out").isoformat() if pd.notna(taps_for_day.get("last_tap_out", pd.NaT)) else None,
            "attendance_status": status,
            "leave_types": ", ".join(leave_types),
            "leave_approval_statuses": ", ".join(leave_statuses),
            "has_approved_leave": int(has_approved_leave),
            "session_outside_shift": int(outside_shift),
            "shift_claim_inr": SHIFT_CLAIM_INR if claim_eligible else 0,
        })

    daily = pd.DataFrame(daily_rows)
    daily["work_date"] = pd.to_datetime(daily["work_date"])
    daily["week_start"] = daily["work_date"].dt.to_period("W-SUN").dt.start_time.dt.date.astype(str)
    daily["month_start"] = daily["work_date"].dt.to_period("M").dt.start_time.dt.date.astype(str)

    group_cols = ["employee_id", "employee_name", "employee_role", "people_manager_name", "department"]
    weekly = daily.groupby(group_cols + ["week_start"], as_index=False).agg(
        scheduled_days=("work_date", "count"),
        weekly_vdi_session_hours=("vdi_session_hours", "sum"),
        average_vdi_hours=("vdi_session_hours", "mean"),
        full_days=("attendance_status", lambda col: (col == "PRESENT_FULL_DAY").sum()),
        half_days=("attendance_status", lambda col: (col == "PRESENT_HALF_DAY").sum()),
        absent_days=("attendance_status", lambda col: (col == "ABSENT").sum()),
        approved_leave_days=("has_approved_leave", "sum"),
        afternoon_shift_claim_inr=("shift_claim_inr", "sum"),
        review_days=("session_outside_shift", "sum"),
    )
    monthly = daily.groupby(group_cols + ["month_start"], as_index=False).agg(
        scheduled_days=("work_date", "count"),
        monthly_vdi_session_hours=("vdi_session_hours", "sum"),
        average_vdi_hours=("vdi_session_hours", "mean"),
        full_days=("attendance_status", lambda col: (col == "PRESENT_FULL_DAY").sum()),
        half_days=("attendance_status", lambda col: (col == "PRESENT_HALF_DAY").sum()),
        absent_days=("attendance_status", lambda col: (col == "ABSENT").sum()),
        approved_leave_days=("has_approved_leave", "sum"),
        afternoon_shift_claim_inr=("shift_claim_inr", "sum"),
        review_days=("session_outside_shift", "sum"),
    )
    return daily, weekly, monthly


def load(sources: dict[str, pd.DataFrame], daily: pd.DataFrame, weekly: pd.DataFrame, monthly: pd.DataFrame) -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as connection:
        for name, frame in sources.items():
            frame.to_sql(f"raw_{name}", connection, if_exists="replace", index=False)
        daily.to_sql("daily_attendance", connection, if_exists="replace", index=False)
        weekly.to_sql("weekly_attendance", connection, if_exists="replace", index=False)
        monthly.to_sql("monthly_attendance", connection, if_exists="replace", index=False)


def main() -> None:
    sources = read_sources()
    daily, weekly, monthly = transform(sources)
    load(sources, daily, weekly, monthly)
    print(f"ETL complete: {len(daily)} employee-day rows loaded to {DB_PATH}")


if __name__ == "__main__":
    main()

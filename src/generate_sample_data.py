"""Generate deterministic, synthetic attendance source CSVs."""

from __future__ import annotations

import csv
from datetime import date, datetime, time, timedelta
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
EMPLOYEES = [
    ("E2001", "Priya Desai", "Engineering", "", "GENERAL", "People Manager"),
    ("E2002", "Rohan Kapoor", "Finance", "", "AFTERNOON", "People Manager"),
    ("E2003", "Sana Iqbal", "Operations", "", "GENERAL", "People Manager"),
    ("E2004", "Arjun Menon", "Product", "", "AFTERNOON", "People Manager"),
    ("E1001", "Aarav Mehta", "Engineering", "Priya Desai", "GENERAL", "Data Engineer"),
    ("E1002", "Diya Nair", "Engineering", "Priya Desai", "AFTERNOON", "Data Analyst"),
    ("E1003", "Kabir Rao", "Engineering", "Priya Desai", "GENERAL", "Software Engineer"),
    ("E1004", "Mira Shah", "Engineering", "Priya Desai", "AFTERNOON", "QA Engineer"),
    ("E1005", "Neel Iyer", "Finance", "Rohan Kapoor", "GENERAL", "Financial Analyst"),
    ("E1006", "Anika Bose", "Finance", "Rohan Kapoor", "AFTERNOON", "Accountant"),
    ("E1007", "Dev Malhotra", "Finance", "Rohan Kapoor", "GENERAL", "Data Analyst"),
    ("E1008", "Isha Kulkarni", "Finance", "Rohan Kapoor", "AFTERNOON", "Finance Associate"),
    ("E1009", "Veer Khanna", "Operations", "Sana Iqbal", "GENERAL", "Operations Analyst"),
    ("E1010", "Tara Srinivasan", "Operations", "Sana Iqbal", "AFTERNOON", "Operations Associate"),
    ("E1011", "Yash Bhat", "Operations", "Sana Iqbal", "GENERAL", "Support Analyst"),
    ("E1012", "Nisha Thomas", "Operations", "Sana Iqbal", "AFTERNOON", "Process Associate"),
    ("E1013", "Reyansh Gupta", "Product", "Arjun Menon", "GENERAL", "Product Analyst"),
    ("E1014", "Aditi Rao", "Product", "Arjun Menon", "AFTERNOON", "UX Researcher"),
    ("E1015", "Kunal Sethi", "Product", "Arjun Menon", "GENERAL", "Product Designer"),
    ("E1016", "Meera Pillai", "Product", "Arjun Menon", "AFTERNOON", "Product Associate"),
]

HOURS_PATTERN = [7.0, 6.5, 6.0, 4.0, 3.5, 7.0, 0.0, 6.5, 5.0, 7.0]


def write_csv(name: str, fieldnames: list[str], rows: list[dict]) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with (RAW_DIR / name).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def iso_local(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%S") + "+05:30"


def main() -> None:
    employee_rows = [
        {"employee_id": emp_id, "employee_name": name, "department": dept, "people_manager_name": manager, "role": role}
        for emp_id, name, dept, manager, _, role in EMPLOYEES
    ]
    shift_rows: list[dict] = []
    session_rows: list[dict] = []
    tap_rows: list[dict] = []
    leave_rows = [
        {"leave_id": "L0001", "employee_id": "E1005", "leave_date": "2026-11-12", "leave_type": "Casual", "approval_status": "APPROVED", "days": 1},
        {"leave_id": "L0002", "employee_id": "E1010", "leave_date": "2026-11-23", "leave_type": "Sick", "approval_status": "PENDING", "days": 1},
        {"leave_id": "L0003", "employee_id": "E2001", "leave_date": "2026-11-27", "leave_type": "Planned", "approval_status": "APPROVED", "days": 1},
    ]

    workdays = [
        date(2026, 11, day)
        for day in range(2, 28)
        if date(2026, 11, day).weekday() < 5
    ]

    for emp_index, (emp_id, _name, _dept, _manager, shift_code, _role) in enumerate(EMPLOYEES):
        shift_start = time(9, 0) if shift_code == "GENERAL" else time(14, 0)
        shift_end = time(17, 0) if shift_code == "GENERAL" else time(22, 0)

        for day_index, work_date in enumerate(workdays):
            shift_rows.append({
                "employee_id": emp_id,
                "work_date": work_date.isoformat(),
                "shift_code": shift_code,
                "shift_start": shift_start.strftime("%H:%M:%S"),
                "shift_end": shift_end.strftime("%H:%M:%S"),
                "break_hours": 1,
            })

            total_hours = HOURS_PATTERN[(day_index + 2 * emp_index) % len(HOURS_PATTERN)]
            shift_start_dt = datetime.combine(work_date, shift_start)
            # Sessions start at shift time and may be split by a 30-minute gap.
            if total_hours > 0:
                if day_index % 3 == 1 and total_hours >= 6:
                    first_minutes = int(total_hours * 60 / 2)
                    second_minutes = int(total_hours * 60) - first_minutes
                    first_out = shift_start_dt + timedelta(minutes=first_minutes)
                    second_in = first_out + timedelta(minutes=30)
                    second_out = second_in + timedelta(minutes=second_minutes)
                    session_rows.extend([
                        {"session_id": f"S-{emp_id}-{work_date:%Y%m%d}-A", "employee_id": emp_id, "login_ts": iso_local(shift_start_dt), "logout_ts": iso_local(first_out)},
                        {"session_id": f"S-{emp_id}-{work_date:%Y%m%d}-B", "employee_id": emp_id, "login_ts": iso_local(second_in), "logout_ts": iso_local(second_out)},
                    ])
                else:
                    logout_dt = shift_start_dt + timedelta(minutes=int(total_hours * 60))
                    session_rows.append({
                        "session_id": f"S-{emp_id}-{work_date:%Y%m%d}-A",
                        "employee_id": emp_id,
                        "login_ts": iso_local(shift_start_dt),
                        "logout_ts": iso_local(logout_dt),
                    })

            # Tap spans intentionally do not imply that all intervening time was worked.
            if (day_index + emp_index) % 7 != 0:
                tap_in = shift_start_dt - timedelta(minutes=5 + emp_index)
                tap_out = datetime.combine(work_date, shift_end) + timedelta(minutes=3 + day_index % 9)
                tap_rows.extend([
                    {"event_id": f"T-{emp_id}-{work_date:%Y%m%d}-IN", "employee_id": emp_id, "event_type": "TAP_IN", "event_ts": iso_local(tap_in)},
                    {"event_id": f"T-{emp_id}-{work_date:%Y%m%d}-OUT", "employee_id": emp_id, "event_type": "TAP_OUT", "event_ts": iso_local(tap_out)},
                ])

    write_csv("employees.csv", ["employee_id", "employee_name", "department", "people_manager_name", "role"], employee_rows)
    write_csv("shift_assignments.csv", ["employee_id", "work_date", "shift_code", "shift_start", "shift_end", "break_hours"], shift_rows)
    write_csv("vdi_sessions.csv", ["session_id", "employee_id", "login_ts", "logout_ts"], session_rows)
    write_csv("tap_events.csv", ["event_id", "employee_id", "event_type", "event_ts"], tap_rows)
    write_csv("leave_records.csv", ["leave_id", "employee_id", "leave_date", "leave_type", "approval_status", "days"], leave_rows)
    print(f"Generated {len(workdays)} weekdays for {len(EMPLOYEES)} synthetic employees in {RAW_DIR}")


if __name__ == "__main__":
    main()

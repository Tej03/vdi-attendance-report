-- Run with SQLite after `python src/attendance_etl.py`.

-- Weekly totals for one employee.
SELECT employee_id, employee_name, employee_role, people_manager_name, department, week_start,
       scheduled_days, weekly_vdi_session_hours, average_vdi_hours,
       full_days, half_days, absent_days, approved_leave_days,
       afternoon_shift_claim_inr, review_days
FROM weekly_attendance
WHERE employee_id = 'E1002'
ORDER BY week_start;

-- Monthly department summary.
SELECT employee_id, employee_name, employee_role, people_manager_name,
       department, month_start, scheduled_days, monthly_vdi_session_hours,
       average_vdi_hours, full_days, half_days, absent_days,
       approved_leave_days, afternoon_shift_claim_inr, review_days
FROM monthly_attendance
ORDER BY month_start, employee_name;

-- Monthly department summary.
SELECT department, month_start,
       SUM(monthly_vdi_session_hours) AS monthly_vdi_session_hours,
       SUM(full_days) AS full_days,
       SUM(half_days) AS half_days,
       SUM(absent_days) AS absent_days,
       SUM(approved_leave_days) AS approved_leave_days,
       SUM(afternoon_shift_claim_inr) AS shift_claim_inr
FROM monthly_attendance
GROUP BY department, month_start
ORDER BY month_start, department;

-- Daily detail behind the report.
SELECT work_date, shift_code, first_vdi_login, last_vdi_logout,
       vdi_session_span_hours, vdi_session_hours, first_tap_in, last_tap_out,
       attendance_status, leave_types, leave_approval_statuses, shift_claim_inr
FROM daily_attendance
WHERE employee_id = 'E1002'
ORDER BY work_date;

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st


DB_PATH = Path(__file__).resolve().parent / "data" / "processed" / "attendance.db"
STATUS_COLORS = {
    "PRESENT_FULL_DAY": "#159570",
    "PRESENT_HALF_DAY": "#f0a83a",
    "ABSENT": "#e56b6f",
}
STATUS_LABELS = {
    "PRESENT_FULL_DAY": "🟢 Present · Full day",
    "PRESENT_HALF_DAY": "🟡 Present · Half day",
    "ABSENT": "🔴 Absent",
}

st.set_page_config(page_title="VDI Attendance Report", page_icon="🕒", layout="wide")
st.markdown(
    """
    <style>
      .stApp { background: linear-gradient(145deg, #f4f8ff 0%, #f8f7ff 48%, #f4fbf8 100%); }
      html, body, [data-testid="stAppViewContainer"], [data-testid="stAppViewContainer"] * { color: #24324a; }
      h1, h2, h3, h4, p, label, [data-testid="stSidebar"] * { color: #24324a; }
      [data-testid="stHeader"] { background: rgba(245,247,252,.92); }
      [data-baseweb="select"] > div { background-color: #ffffff; color: #24324a; border-color: #cbd5e5; }
      [data-baseweb="radio"] label { color: #24324a !important; }
      .block-container { padding-top: 1.5rem; padding-bottom: 3rem; max-width: 1500px; }
      [data-testid="stSidebar"] { background: #f0f4fc; border-right: 1px solid #e0e8f5; }
      [data-testid="stMetric"] {
        background: rgba(255,255,255,.92); border: 1px solid #e3eaf5;
        border-radius: 18px; padding: 18px 20px; box-shadow: 0 8px 24px rgba(36,65,115,.06);
      }
      [data-testid="stMetricLabel"] p { color: #63718a; font-weight: 650; }
      [data-testid="stMetricValue"] { color: #172b4d; }
      div[data-testid="stDataFrame"] { border: 1px solid #e2e9f3; border-radius: 16px; overflow: hidden; }
      .hero {
        padding: 26px 30px; border-radius: 24px; color: white; margin: 0 0 22px 0;
        background: linear-gradient(110deg, #263d78 0%, #4e62b5 55%, #46a98b 100%);
        box-shadow: 0 16px 36px rgba(43,67,128,.18);
      }
      .hero-kicker { text-transform: uppercase; letter-spacing: .12em; font-size: .76rem; opacity: .82; font-weight: 700; }
      .hero h1 { color: white; margin: 7px 0 5px 0; font-size: 2rem; }
      .hero p { color: rgba(255,255,255,.85); margin: 0; font-size: 1rem; }
      .section-note { color: #66748b; margin-top: -8px; font-size: .9rem; }
      .download-label { font-weight: 700; color: #263b68; margin-bottom: 6px; }
    </style>
    """,
    unsafe_allow_html=True,
)

if not DB_PATH.exists():
    try:
        from src.attendance_etl import main as build_database

        with st.spinner("Preparing the attendance report from the sample CSV files…"):
            build_database()
    except Exception as exc:
        st.error(f"Could not prepare the report database: {exc}")
        st.stop()

with sqlite3.connect(DB_PATH) as connection:
    employees = pd.read_sql_query(
        "SELECT DISTINCT employee_id, employee_name FROM daily_attendance ORDER BY employee_name", connection
    )
    daily = pd.read_sql_query("SELECT * FROM daily_attendance ORDER BY work_date", connection)

st.sidebar.markdown("## Report filters")
employee_options = {f"{row.employee_name} ({row.employee_id})": row.employee_id for row in employees.itertuples(index=False)}
selected_employee = st.sidebar.selectbox("Employee", ["All employees"] + list(employee_options))
period_type = st.sidebar.radio("Report period", ["Weekly", "Monthly"], horizontal=True)

if selected_employee == "All employees":
    view = daily.copy()
else:
    view = daily[daily["employee_id"] == employee_options[selected_employee]].copy()

if period_type == "Weekly":
    view["period"] = pd.to_datetime(view["work_date"]).dt.to_period("W-SUN").dt.start_time.dt.strftime("%Y-%m-%d")
    period_label = "Week starting (Monday)"
else:
    view["period"] = pd.to_datetime(view["work_date"]).dt.to_period("M").dt.strftime("%Y-%m")
    period_label = "Month"

periods = sorted(view["period"].dropna().unique())
if not periods:
    st.error("No attendance rows are available for this employee and report period.")
    st.stop()
selected_period = st.sidebar.selectbox(period_label, periods, index=len(periods) - 1)
if selected_period is None:
    selected_period = periods[-1]
report = view[view["period"] == selected_period].copy()
employee_label = "All employees" if selected_employee == "All employees" else selected_employee

st.markdown(
    f"""
    <div class="hero">
      <div class="hero-kicker">Attendance overview · IST</div>
      <h1>People, time &amp; attendance</h1>
      <p>{employee_label} &nbsp;·&nbsp; {period_type} report &nbsp;·&nbsp; {selected_period}</p>
    </div>
    """,
    unsafe_allow_html=True,
)

total_hours = report["vdi_session_hours"].sum()
full_days = (report["attendance_status"] == "PRESENT_FULL_DAY").sum()
half_days = (report["attendance_status"] == "PRESENT_HALF_DAY").sum()
absent_days = (report["attendance_status"] == "ABSENT").sum()
claims = report["shift_claim_inr"].sum()

cards = st.columns(5)
cards[0].metric("VDI session hours", f"{total_hours:.1f} h")
cards[1].metric("Full days", int(full_days))
cards[2].metric("Half days", int(half_days))
cards[3].metric("Absent days", int(absent_days))
cards[4].metric("Shift claim", f"₹{claims:,.0f}")

st.subheader("Daily time report")
st.markdown('<p class="section-note">Employee ID and manager are included on every row. Use the filters to narrow this list.</p>', unsafe_allow_html=True)
columns = [
    "employee_id", "employee_name", "employee_role", "people_manager_name",
    "work_date", "shift_code", "first_vdi_login", "last_vdi_logout",
    "vdi_session_span_hours", "vdi_session_hours", "first_tap_in", "last_tap_out",
    "attendance_status", "leave_types", "leave_approval_statuses", "shift_claim_inr",
]
display = report[columns].copy()
display["work_date"] = pd.to_datetime(display["work_date"]).dt.strftime("%a, %d %b %Y")
for time_column in ["first_vdi_login", "last_vdi_logout", "first_tap_in", "last_tap_out"]:
    parsed = pd.to_datetime(display[time_column], utc=True, errors="coerce")
    display[time_column] = parsed.dt.tz_convert("Asia/Kolkata").dt.strftime("%H:%M")
display["people_manager_name"] = display["people_manager_name"].replace("", "—").fillna("—")
display["attendance_status"] = display["attendance_status"].map(STATUS_LABELS).fillna(display["attendance_status"])
display = display.rename(columns={
    "employee_id": "Employee ID", "employee_name": "Employee", "employee_role": "Role",
    "people_manager_name": "People Manager", "work_date": "Date", "shift_code": "Shift",
    "first_vdi_login": "First VDI login", "last_vdi_logout": "Last VDI logout",
    "vdi_session_span_hours": "Login to logout span (h)", "vdi_session_hours": "VDI session hours",
    "first_tap_in": "First office tap", "last_tap_out": "Last office tap",
    "attendance_status": "Attendance", "leave_types": "Leave type",
    "leave_approval_statuses": "Leave approval", "shift_claim_inr": "Shift claim (INR)",
})
st.dataframe(
    display,
    use_container_width=True,
    hide_index=True,
    column_config={
        "VDI session hours": st.column_config.ProgressColumn(
            "VDI session hours", min_value=0, max_value=8, format="%.2f"
        ),
        "Attendance": st.column_config.TextColumn("Attendance", width="medium"),
        "Employee ID": st.column_config.TextColumn("Employee ID", width="small"),
    },
)

st.subheader("Download this report")
summary = report.groupby(
    ["employee_id", "employee_name", "employee_role", "people_manager_name", "department"],
    as_index=False,
).agg(
    scheduled_days=("work_date", "count"),
    total_vdi_session_hours=("vdi_session_hours", "sum"),
    average_vdi_session_hours=("vdi_session_hours", "mean"),
    full_days=("attendance_status", lambda col: (col == "PRESENT_FULL_DAY").sum()),
    half_days=("attendance_status", lambda col: (col == "PRESENT_HALF_DAY").sum()),
    absent_days=("attendance_status", lambda col: (col == "ABSENT").sum()),
    approved_leave_days=("has_approved_leave", "sum"),
    shift_claim_inr=("shift_claim_inr", "sum"),
)
summary["period_type"] = period_type
summary["period"] = selected_period
download_cols = st.columns(2)
file_period = selected_period.replace("-", "")
file_scope = "all_employees" if selected_employee == "All employees" else employee_options[selected_employee]
with download_cols[0]:
    st.markdown('<div class="download-label">Daily detail</div>', unsafe_allow_html=True)
    st.download_button(
        "⬇️ Download daily rows (CSV)",
        data=display.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"attendance_daily_{period_type.lower()}_{file_period}_{file_scope}.csv",
        mime="text/csv",
        use_container_width=True,
    )
with download_cols[1]:
    st.markdown('<div class="download-label">Employee summary</div>', unsafe_allow_html=True)
    st.download_button(
        "⬇️ Download summary (CSV)",
        data=summary.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"attendance_summary_{period_type.lower()}_{file_period}_{file_scope}.csv",
        mime="text/csv",
        use_container_width=True,
    )

left, right = st.columns([1.5, 1])
with left:
    st.subheader("VDI session hours by day")
    chart_data = report.copy()
    chart_data["work_date"] = pd.to_datetime(chart_data["work_date"]).dt.strftime("%b %d")
    if selected_employee == "All employees":
        chart_data = chart_data.groupby("work_date", as_index=False)["vdi_session_hours"].mean()
        chart_data = chart_data.rename(columns={"vdi_session_hours": "Average VDI hours per employee"})
        fig = px.bar(chart_data, x="work_date", y="Average VDI hours per employee", color_discrete_sequence=["#6378d5"])
    else:
        chart_data["attendance_label"] = chart_data["attendance_status"].map(STATUS_LABELS)
        label_colors = {STATUS_LABELS[key]: value for key, value in STATUS_COLORS.items()}
        fig = px.bar(
            chart_data, x="work_date", y="vdi_session_hours", color="attendance_label",
            color_discrete_map=label_colors,
            category_orders={"attendance_label": [STATUS_LABELS[key] for key in STATUS_COLORS]},
            hover_data=["first_vdi_login", "last_vdi_logout", "vdi_session_span_hours"],
        )
        fig.update_layout(legend_title_text="Attendance")
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(255,255,255,.65)",
        font_color="#344563", margin=dict(l=12, r=12, t=16, b=12),
        xaxis_title="Date", yaxis_title="Hours", legend=dict(orientation="h", y=1.12, x=0),
    )
    fig.update_yaxes(range=[0, 8], gridcolor="#e8edf5")
    st.plotly_chart(fig, use_container_width=True)
with right:
    st.subheader("Attendance distribution")
    counts = report["attendance_status"].value_counts().rename_axis("Status").reset_index(name="Days")
    counts["Label"] = counts["Status"].map(STATUS_LABELS)
    fig = px.pie(
        counts, names="Label", values="Days", hole=0.62,
        color="Label", color_discrete_map={STATUS_LABELS[key]: value for key, value in STATUS_COLORS.items()},
    )
    fig.update_traces(textposition="inside", textinfo="percent+value", marker_line_color="white", marker_line_width=3)
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", font_color="#344563",
        margin=dict(l=12, r=12, t=16, b=12), legend_title_text="Status",
    )
    st.plotly_chart(fig, use_container_width=True)

st.caption("Tap spans and VDI sessions are shown together for comparison. Login-to-logout span is not counted as continuous active time; overlapping VDI sessions are merged before hours are calculated.")

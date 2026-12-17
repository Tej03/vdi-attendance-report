# VDI Attendance Report (VS Code Edition)

A beginner-friendly, local data engineering project. It uses synthetic CSV source data, pandas for the ETL, SQLite for storage and SQL reporting, and Streamlit with Plotly for an interactive weekly/monthly report inspired by the reference image. The dashboard offers CSV downloads for daily detail and employee summaries.

## Pipeline

```text
Synthetic source CSVs -> pandas extract/transform -> SQLite raw + reporting tables -> SQL queries -> Streamlit report
```

The sample data covers 20 synthetic employees on 20 weekdays in November 2026. Four people managers are included as employee records, and reportees reference their manager by name. It includes two shifts, VDI login/logout sessions (including split sessions), office tap events, and mock leave records.

## Business rules

- General shift: 09:00–17:00 IST; afternoon shift: 14:00–22:00 IST.
- One collective break hour is recorded per shift. VDI session hours are the sum of session intervals overlapping the shift; the break is not automatically subtracted because the sample has no break events.
- At least 6.5 hours: Present (full day); at least 4 and under 6.5 hours: Present (half day); under 4 hours: Absent.
- Afternoon shift allowance is ₹500 per full day in this demo. Half-day eligibility is configurable and defaults to false until the policy is confirmed.
- Employee ID, employee name, role, and people manager name are shown in the daily report. Approved and pending leave are shown as separate fields. This is a demo and does not connect to SAP.

VDI session hours mean time logged into the VDI, not verified active work. The report also shows first login and last logout, so the session span can be compared with the sum of sessions. Office taps are a cross-check. Activity categories like the screenshot's productivity breakdown are not generated because no application-usage source data was provided.

## Run in VS Code

1. Open this folder in VS Code.
2. In the integrated terminal, create and activate a virtual environment:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   python -m pip install -r requirements.txt
   ```

3. Regenerate the synthetic source files (optional; they are already included):

   ```bash
   python src/generate_sample_data.py
   ```

4. Run the ETL to load CSVs into `data/processed/attendance.db`:

   ```bash
   python src/attendance_etl.py
   ```

5. Start the interactive report:

   ```bash
   streamlit run app.py
   ```

The project sets Streamlit to a light theme in `.streamlit/config.toml`. Restart Streamlit after changing this setting.

The SQLite database is rebuilt from the CSV inputs each time the ETL script runs, making the pipeline repeatable. The app also creates the database automatically on first launch, which lets a fresh hosted copy start from the committed synthetic CSVs. SQL examples are in `sql/reports.sql`.

To explore the database in VS Code, install a SQLite extension, open `data/processed/attendance.db`, and run queries from `sql/reports.sql`. You can also run the SQL script from the integrated terminal with `sqlite3 data/processed/attendance.db < sql/reports.sql` if the SQLite command-line tool is installed.

## Project structure

```text
app.py                         Streamlit report
data/raw/                      Synthetic source CSVs
data/processed/                Generated SQLite database (ignored by Git)
sql/reports.sql                Weekly and monthly SQL reporting queries
src/generate_sample_data.py    Reproducible synthetic data generator
src/attendance_etl.py          pandas ETL and SQLite load
```

Only synthetic records are included. Do not replace them with real employee records in a personal demo.

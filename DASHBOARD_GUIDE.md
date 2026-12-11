# Interactive ED Decision-Support Dashboard

## Start

From the project folder, activate the existing virtual environment and run:

```bash
.\.venv\Scripts\python.exe -m streamlit run dashboard.py
```

Install the project dependencies first if needed:

```bash
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## What the dashboard does

The dashboard executes the `EventGraphSimulator` directly for user-selected scenarios and parameters. It does not replay static CSV files.

- **Baseline:** Reference Portugal ED staffing and treatment-place configuration (`Orange 20`, `Yellow 15`, `Green 22`).
- **Extra triage nurse:** Adds one triage nurse to both day (`09:00–21:00`) and night (`21:00–09:00`) shifts.
- **Fast-track stream:** Marks a configurable percentage (`0–100%`) of Green patients as eligible for priority over ordinary Green patients (never over Orange or Yellow), using existing Green doctors/places during the day and existing Yellow doctors/places at night.
- **More ED treatment places:** Requires selecting one or more treatment areas (`Orange`, `Yellow`, `Green`) and entering the exact number of additional places for each area. Doctor staffing remains unchanged.

## Five-tab layout

1. **Overview:** Cohort throughput, right-censoring counts at the horizon, overall waiting time, overall ED LOS, and fast-track vs ordinary Green subgroup breakdown.
2. **Waiting & queues:** Waiting time to first medical observation by priority and by treatment room, time-average queue lengths, and strictly separated length-of-stay metrics (`ED LOS` from registration completion to medical exit, `Treatment-room LOS` from first treatment start to medical exit, and `Total modeled ED time` from arrival to medical exit).
3. **Resources:** Physician utilization (`Orange`, `Yellow`, `Green`), triage nurse and administrative staff utilization, and ED treatment-place utilization with configured capacities.
4. **Scenario comparison:** Paired statistical comparisons (Scenario minus Baseline) with 95% confidence intervals, paired t-test p-values, and CSV downloads for both paired summaries and replication-level rows.
5. **Validation:** Side-by-side comparison of the current Baseline run against Castanheira-Pinto et al. (2021) published targets and transparent documentation of the waiting-time validation gap.

## Reproducibility & exports

Each scenario uses the same random seed for a given replication index (common random numbers). Runs are saved automatically under `results/dashboard_runs/` as CSV replication tables and JSON configuration metadata, and can also be exported directly from the **Scenario comparison** tab.

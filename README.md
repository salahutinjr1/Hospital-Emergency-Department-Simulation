# Hospital-Emergency-Department-Simulation 

A modular, reproducible **Event Graph / next-event Discrete-Event Simulation (DES)** of a public hospital Emergency Department (ED) in Python, grounded in the northern Portugal ED case study by Castanheira-Pinto et al. (2021), *Applied Sciences* 11(2), 805 (`10.3390/app11020805`).

## Model Overview & Boundary

- **Patient flow:** Arrival → Registration → Triage (reveals latent priority) → Priority Treatment Queue → First Intervention → Miscellaneous Actions (cubicle held, doctor free) → Second Intervention (priority over first) → Medical Exit from ED treatment area.
- **Priority & fast-track discipline:** `Orange > Yellow > Fast-track Green > Ordinary Green` (FIFO within class). Fast-track is modeled strictly as a priority subclass within Green using existing Green resources by day (`09:00–21:00`) and existing Yellow resources at night (`21:00–09:00`), without dedicated doctors or rooms.
- **Baseline capacity:**
  - **Staffing (Day / Night):** Admin `2 / 1`, Triage nurses `3 / 1`, Orange doctors `2 / 2`, Yellow doctors `3 / 2`, Green doctors `2 / 0`.
  - **ED treatment places:** Orange `20`, Yellow `15`, Green `22` (`57` total cubicles).
- **KPI & censoring definitions:**
  - **Wait to first observation:** `triage_end -> treatment_start`.
  - **ED Length of Stay (ED LOS):** `registration_end -> medical_discharge` (reported separately from treatment-room LOS `treatment_start -> medical_discharge` and total modeled ED time `arrival_time -> medical_discharge`).
  - **Right-censoring:** Post-warm-up cohort KPIs report eligible, completed, and horizon-censored counts alongside Kaplan-Meier Restricted Mean Survival Time (RMST) without fabricating completion times.
- **Excluded scope:** Inpatient ward beds, admission probability, inpatient boarding, and diagnosis-specific laboratory/imaging sub-pathways.

## Key Results (30 Replications, 90 Days, 7-Day Warm-Up)

| Scenario | Orange Wait (min) | Yellow Wait (min) | Green Wait (min) | Yellow ED LOS (min) | Key Finding |
|---|---:|---:|---:|---:|---|
| **Baseline** | 6.29 | 19.31 | 33.46 | 118.46 | Doctor util: Orange 33.9%, Yellow 73.1%, Green 72.8% |
| **Extra triage nurse** | 6.46 | 19.40 | 33.51 | 118.43 | Triage util drops 16.8% → 11.2%; no wait gain (p ≥ 0.24) |
| **Fast-track (50% Green)** | 6.30 | 18.90 | 33.86 | 117.79 | Fast-track Green **16.28 min** vs Ordinary Green **51.49 min** |
| **More ED places (+5/+4/+6)** | 6.51 | **13.52** | **31.46** | **112.63** | Yellow wait **−30.0%** (p < 0.0001); Yellow room util 60.2% → 47.6% |

- **Validation status:** Arrival takt times (`12.58 / 12.04 / 70.84 min` vs `13 / 12 / 69 min`) and physician utilizations align closely with Castanheira-Pinto et al. (2021), while baseline Yellow and Green waiting times remain below published benchmarks (`162` and `74 min`). Sensitivity runs show that longer non-physician cubicle occupancy (`1.5x–2.0x` miscellaneous stay) and higher treatment-time dispersion (`CV = 1.0–1.5`) explain this gap without artificially altering doctor utilization.

## Recommendations, Cost & Risk Summary

Verified hospital salary and cubicle construction unit costs are not supplied in the reference article (no monetary figures are fabricated); trade-offs are evaluated in recurring shift-hours/day, capital vs operating expenditure, and clinical/operational risk:

| Intervention | Resource / Cost Profile | Operational Benefit | Key Clinical & Implementation Risk |
|---|---|---|---|
| **Yellow ED beds (`+4` places)** | One-time capital/fit-out; `+0` staff-hours/day | Cuts Yellow wait `-30.0%` and Yellow ED LOS `-4.9%` | Diminishing returns beyond `+4` places (doctors saturate); space constraint |
| **Fast-track (`50%` Green)** | Near-zero cost (triage queue rule only) | Eligible Green wait drops to `16.28 min` | Shifts delay to ordinary Green (`51.49 min`); clinical-delay risk if mis-triaged |
| **Extra doctor (`+1` Yellow/shift or `+1` Green day)** | High recurring payroll (`+24` or `+12` doctor-hours/day) | Yellow wait `7.02 min` / Green wait `18.19 min` | Lower utilization (`52.7%` Yellow); best reserved for sustained `+10–20%` demand growth |
| **Extra triage nurse (`+1`/shift)** | Recurring payroll (`+24` nurse-hours/day) | None (`p >= 0.24` on all waits) | Opportunity cost: adds recurring staffing cost without relieving downstream bottlenecks |

## Repository Structure

```text
ed_sim_project/
├── config/
│   ├── hospital_parameters.json       # Reference staffing, places, boundaries, and targets
│   ├── input_modeling_spec.json       # Arrival, registration, triage, and treatment specs
│   ├── scenarios.json                 # Four evaluated scenario configurations
│   └── treatment_calibration.json     # Utilization-calibrated treatment-time means
├── data/
│   ├── README.md                      # Data provenance and CC BY 4.0 license notes
│   └── raw/arrival_rates.csv          # 168 weekday × hour digitized arrival rates
├── docs/
│   ├── complete_event_graph.md        # Formal Event Graph specification (E1–E11)
│   ├── input_modeling.md              # Distribution choices and synthetic KS check notes
│   ├── calibration_gap_baseline.md    # Initial uncalibrated baseline diagnostic
│   ├── validation_report.md           # Verification, validation, and gap analysis
│   └── experiment_results.md          # 30-replication results and recommendations
├── src/ed_sim/
│   ├── arrivals.py                    # Piecewise-constant nonhomogeneous Poisson arrivals
│   ├── metrics.py                     # Time-weighted areas & Kaplan-Meier RMST estimator
│   ├── models.py                      # Patient dataclass and timestamps
│   └── simulator.py                   # EventGraphSimulator core engine
├── tests/test_simulator.py            # 13 automated verification & invariant unit tests
├── results/
│   ├── experiments/                   # 120 replications, summary CIs, paired t-tests, 10 PNG plots
│   └── sensitivity/                   # 21-case sensitivity analysis outputs
├── main.py                            # Single-replication CLI runner
├── run_experiments.py                 # 30-replication CRN experiment runner
├── analyze_experiments.py             # 95% Student-t CIs and paired t-tests
├── run_sensitivity.py                 # 21-case sensitivity & validation-gap suite
├── plot_results.py                    # Static Matplotlib chart generator (10 plots)
├── run_all.py                         # Full pipeline runner
├── dashboard.py                       # 5-tab interactive Streamlit decision-support app
├── DASHBOARD_GUIDE.md                 # Dashboard usage guide
└── requirements.txt
```

## Quick Start & Reproducible Execution

Activate or use the project virtual environment (`.venv`):

```bash
# 1. Run all 13 automated unit & invariant tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# 2. Run a single smoke replication with event-by-event invariant checks
.\.venv\Scripts\python.exe main.py --days 9 --warmup-days 1 --seed 20261210 --debug-invariants

# 3. Run the entire pipeline (120 experiments, 21-case sensitivity, stats, 10 plots)
.\.venv\Scripts\python.exe run_all.py --replications 30 --days 90 --warmup-days 7 --base-seed 20261210

# 4. Launch the 5-tab interactive Streamlit dashboard
.\.venv\Scripts\python.exe -m streamlit run dashboard.py
```

Use `--resume` with `run_experiments.py`, `run_sensitivity.py`, or `run_all.py` to reuse existing replication/sensitivity outputs when rebuilding tables or plots. You can also run `.\.venv\Scripts\python.exe run_sensitivity.py --replications 10` standalone.

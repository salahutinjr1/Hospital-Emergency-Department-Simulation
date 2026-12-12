# Scenario Experiments and Output Analysis

## 1. Experiment design

- Four configurations: baseline plus three what-if scenarios (`config/scenarios.json`).
- 30 independent replications per configuration (120 replications total).
- 90 simulated days (`2,160 hours`) per replication; first 7 days excluded as warm-up, leaving an 83-day measurement window.
- Common Random Numbers (CRN): the same seed (`20261210 + rep - 1`) is used for replication `rep` across scenarios, preserving identical arrival realizations.
- Post-warm-up cohort metrics report eligible, observed/completed, and horizon-censored counts using Kaplan-Meier Restricted Mean Survival Time (RMST).
- Scenario means are reported with two-sided 95% Student-t confidence intervals (`df = 29`); paired t-tests compare each scenario against baseline.

## 2. Scenario definitions

| Scenario | Configuration |
|---|---|
| Baseline | Reference staffing and ED treatment-place capacity (`Orange 20`, `Yellow 15`, `Green 22`) with calibrated priority treatment-time means. |
| Extra triage nurse | Add `+1` triage nurse to both day (`3 -> 4`) and night (`1 -> 2`) shifts. |
| Fast-track | Prioritize `50%` of Green patients ahead of ordinary Green patients (`Orange > Yellow > Fast-track Green > Ordinary Green`), using existing Green doctors/places by day and existing Yellow doctors/places at night. |
| More ED treatment places | Area-specific additions (`+5 Orange`, `+4 Yellow`, `+6 Green`, yielding `25`, `19`, and `28` places). Physician staffing is unchanged. |

## 3. Waiting time to first medical observation

Values are minutes (95% CI across 30 replications, KM RMST):

| Scenario | Orange | Yellow | Green (overall) | Fast-track Green | Ordinary Green |
|---|---:|---:|---:|---:|---:|
| Baseline | 6.29 (5.93–6.66) | 19.31 (18.46–20.17) | 33.46 (32.32–34.61) | — | 33.46 (32.32–34.61) |
| Extra triage nurse | 6.46 (6.03–6.88) | 19.40 (18.54–20.26) | 33.51 (32.28–34.74) | — | 33.51 (32.28–34.74) |
| Fast-track | 6.30 (5.87–6.72) | 18.90 (18.11–19.69) | 33.86 (32.85–34.88) | 16.28 (15.82–16.73) | 51.49 (49.62–53.35) |
| More ED places | 6.51 (6.15–6.87) | 13.52 (12.86–14.18) | 31.46 (30.14–32.78) | — | 31.46 (30.14–32.78) |

## 4. ED Length of Stay and time-average queue lengths

ED LOS is defined as `registration_end -> medical_discharge` (95% CI across 30 replications):

| Scenario | Orange ED LOS (min) | Yellow ED LOS (min) | Green ED LOS (min) | Yellow queue (pts) | Green queue (pts) |
|---|---:|---:|---:|---:|---:|
| Baseline | 242.03 (240.49–243.57) | 118.46 (117.47–119.45) | 93.29 (92.09–94.49) | 1.608 (1.535–1.681) | 2.666 (2.569–2.763) |
| Extra triage nurse | 242.88 (241.53–244.23) | 118.43 (117.38–119.47) | 93.39 (92.09–94.69) | 1.615 (1.540–1.689) | 2.670 (2.567–2.772) |
| Fast-track | 242.61 (240.92–244.30) | 117.79 (116.90–118.68) | 93.85 (92.76–94.93) | 1.573 (1.505–1.641) | 2.698 (2.612–2.783) |
| More ED places | 242.55 (241.11–243.98) | 112.63 (111.80–113.45) | 91.27 (89.88–92.67) | 1.125 (1.069–1.181) | 2.506 (2.396–2.617) |

## 5. Medical staff and treatment-place utilization

| Scenario | Triage nurses | Orange doctors | Yellow doctors | Green doctors | Yellow places | Green places |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 16.8% | 33.9% | 73.1% | 72.8% | 60.2% | 16.7% |
| Extra triage nurse | 11.2% | 33.9% | 73.0% | 73.0% | 60.2% | 16.7% |
| Fast-track | 16.8% | 34.0% | 73.0% | 72.9% | 60.1% | 16.7% |
| More ED places | 16.8% | 33.9% | 73.0% | 72.8% | 47.6% | 13.1% |

## 6. Paired statistical comparisons against baseline

- **Extra triage nurse:** Reduces triage utilization from `16.8%` to `11.2%`, but produces no statistically significant reduction in Orange (`p = 0.24`), Yellow (`p = 0.81`), or Green (`p = 0.93`) waiting time, nor in ED LOS.
- **Fast-track:** Because no doctors or cubicles are added, overall Green wait (`+0.40 min`, 95% CI `-0.55 to +1.35`, `p = 0.39`), Yellow wait (`-0.42 min`, `p = 0.25`), and Orange wait (`+0.00 min`, `p = 0.99`) do not change significantly in aggregate. Within Green, however, eligible fast-track patients average `16.28 min` wait while ordinary Green patients average `51.49 min`.
- **More ED treatment places:** Yellow waiting time falls by `-5.80 min` (`-30.0%`, 95% CI `-6.42 to -5.17`, `p < 0.0001`), Yellow ED LOS falls by `-5.83 min` (`-4.9%`, `p < 0.0001`), and Green waiting time falls by `-2.00 min` (`-6.0%`, `p < 0.0001`). Orange wait is unchanged (`+0.22 min`, `p = 0.14`).

## 7. Sensitivity summary (`results/sensitivity/sensitivity_summary.csv`)

A 10-replication sensitivity sweep across 21 cases confirms:
- **Warm-up robustness:** `0`, `7`, and `14`-day warm-up windows produce nearly identical Yellow (`18.67 / 18.74 / 18.59 min`) and Green (`32.94 / 32.70 / 32.46 min`) waits.
- **Area-specific bed additions:** Adding `+4` Yellow places alone yields nearly the full Yellow wait drop (`18.74 -> 13.48 min`, `+8` gives `13.14 min`), whereas adding `+6` Green places has zero effect (`32.70 min`).
- **Fast-track eligibility sweep (`25% / 50% / 75%`):** Overall Green wait stays `~33.04 min` while fast-track vs ordinary Green wait shifts from `13.90 vs 39.44 min` (`25%`), to `16.40 vs 49.72 min` (`50%`), to `21.07 vs 69.11 min` (`75%`).

## 8. Operational recommendations, cost, and risk analysis

1. **Prioritize targeted Yellow ED treatment-place expansion (`+4 Yellow` places):** Relieves urgent Yellow waiting (`-30.0%` in the 4-room expansion; `18.74 -> 13.48 min` in the Yellow-only sensitivity run) via a one-time capital expenditure (`0` added staff-hours/day). Adding Green places has no effect (`32.70 min`) because Green cubicle occupancy is `16.7%`.
2. **Use fast-track strictly as a guarded within-Green clinical prioritization policy:** Cuts eligible Green wait (`16.28 min`) at near-zero direct cost (`0` added beds or staff), but transfers delay to ordinary Green patients (`51.49 min` at `50%` share; `69.11 min` at `75%` share), creating clinical-delay risk if mis-triaged.
3. **Reserve physician additions for sustained volume growth; avoid adding triage nurses first:** Adding `+1` Yellow doctor per shift (`+24 doctor-hours/day`) lowers Yellow wait to `7.02 min` but incurs high recurring payroll and drops Yellow doctor utilization to `52.7%`; adding `+1` triage nurse (`+24 nurse-hours/day`) lowers triage utilization (`16.8% -> 11.2%`) with zero downstream wait improvement (`p >= 0.24`).

| Option | Resource / cost profile | Primary impact | Clinical & operational risks |
|---|---|---|---|
| **Yellow cubicles (`+4`)** | One-time capital/fit-out; `+0` staff-hours/day | Yellow wait `-30%`, Yellow ED LOS `-4.9%` | Diminishing returns beyond `+4` places; floor-space limit; baseline wait underprediction |
| **Fast-track (`50%` Green)** | Near-zero direct cost (triage/workflow rule) | Fast-track Green `16.28 min`; overall Green unchanged | Delays ordinary Green (`51.49 min`); deterioration risk if mis-triaged |
| **Extra doctor (`+1` Yellow/shift or `+1` Green day)** | High recurring payroll (`+24` or `+12` doctor-hours/day) | Yellow wait `7.02 min` or Green wait `18.19 min` | Recurring cost burden; lower utilization (`52.7%`); needed if demand grows `+10–20%` |
| **Extra triage nurse (`+1`/shift)** | Recurring payroll (`+24` nurse-hours/day) | No wait or ED LOS improvement (`p >= 0.24`) | Opportunity cost: recurring staffing expense without bottleneck relief |

*Cost-data limitation:* Verified hospital salary rates and cubicle construction costs are unavailable in Castanheira-Pinto et al. (2021), and local monetary figures are not fabricated; cost trade-offs are evaluated via recurring shift-hours/day, capital-vs-operating structure, and operational/clinical risk. Combined interventions were not simulated and should not be assumed additive.

## 9. Reproducibility files

- `results/experiments/replications.csv` — 120 replication rows (30 per scenario).
- `results/experiments/replications/` — individual JSON output for each replication.
- `results/experiments/analysis/scenario_kpi_summary.csv` — means and 95% confidence intervals.
- `results/experiments/analysis/paired_t_tests.csv` — paired comparisons vs baseline.
- `results/experiments/analysis/plots/` — 10 generated PNG charts.
- `results/sensitivity/sensitivity_summary.csv` — 21-case sensitivity summary.

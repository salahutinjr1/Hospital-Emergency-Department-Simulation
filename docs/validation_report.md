# Verification and Validation Report

## 1. Verification

The Python event engine (`src/ed_sim/`) passed all 13 automated tests in `tests/test_simulator.py`:

1. Arrival generation is reproducible for a fixed seed and produces valid arrival times and priority labels.
2. The digitized arrival profile implies takt times consistent with the reference paper's database values.
3. In the shared Yellow night-shift pool, Yellow patients are selected ahead of Green patients.
4. Second-intervention requests are selected ahead of first-intervention requests for the same eligible doctor pool.
5. Fast-track operates strictly as a priority subclass within Green (`Orange > Yellow > Fast-track Green > Ordinary Green`) using existing Green (day) and Yellow (night) resources.
6. Area-specific treatment-place additions apply strictly to the specified rooms.
7. Extra triage nurse capacity applies from simulation start and across shift transitions.
8. Cross-shift Green patients starting first intervention by day and reaching second intervention at night route cleanly to Yellow doctors while releasing the Green treatment place at discharge.
9. Kaplan-Meier Restricted Mean Survival Time (RMST) matches arithmetic mean without censoring and accounts for right-censored observations without fabricating completion times.
10. ED length of stay (`registration_end -> medical_discharge`) is separated from treatment-room LOS (`treatment_start -> medical_discharge`) and total modeled ED time (`arrival_time -> medical_discharge`).
11. Fast-track subgroup waits (`green_fast_track` vs `green_ordinary`) are tracked separately and replicate deterministically.
12. A short-horizon replication with event-by-event debug invariants completes with zero negative busy counts, zero duplicate queue memberships, zero capacity violations, exact treatment-stage duration conservation, and exact cohort censoring conservation.

## 2. Arrival-flow validation

The average interarrival times implied by the digitized Figure 6 rates are:

| Priority stream | Implied takt time | Published database takt time |
|---|---:|---:|
| Green (Blue aggregated) | 12.58 min | 13 min |
| Yellow | 12.04 min | 12 min |
| Orange | 70.84 min | 69 min |

These values align closely and support the scale and aggregate proportions of the digitized arrival profile, although they do not independently verify every hourly point.

## 3. Treatment-time calibration

Because the reference paper does not supply the full set of diagnosis-specific treatment-time distributions, priority-specific total treatment-time means were calibrated to the published medical-staff utilization targets, accounting for day/night shift hours and night routing of Green patients to the Yellow team (`config/treatment_calibration.json`):

| Treatment group | Calibrated mean total treatment time |
|---|---:|
| Green | 55.40 min |
| Yellow | 94.31 min |
| Orange | 231.21 min |

The coefficient of variation remains `0.60` by assumption. These means are calibrated estimates rather than observed patient-level hospital measurements.

## 4. 30-replication baseline comparison

Across 30 independent 90-day replications (7-day warm-up, 83-day measurement window, base seed `20261210`), baseline room-level and staff KPIs compare against Castanheira-Pinto et al. (2021) as follows:

| KPI | Room / team | Simulation baseline (95% CI) | Published target |
|---|---|---:|---:|
| Wait to first observation | Orange room | 6.29 (5.93–6.66) min | 8.6 min |
| Wait to first observation | Yellow room | 29.30 (28.28–30.32) min | 162 min |
| Wait to first observation | Green room | 21.44 (20.47–22.41) min | 74 min |
| Time-average first-observation queue | Orange room | 0.09 (0.08–0.09) | 0.11 |
| Time-average first-observation queue | Yellow room | 2.95 (2.84–3.05) | 10.0 |
| Time-average first-observation queue | Green room | 1.33 (1.27–1.39) | 2.8 |
| Medical staff utilization | Orange doctors | 33.9% (33.5–34.2%) | 34% |
| Medical staff utilization | Yellow doctors | 73.1% (72.9–73.3%) | 74% |
| Medical staff utilization | Green doctors | 72.8% (72.4–73.2%) | 70% |

Internal Little's Law verification on priority queues is consistent: Yellow priority queue mean `1.608` divided by `0.0831` arrivals/min equals `19.35 min` (simulated `19.31 min`); Green priority queue mean `2.666` divided by `0.0795` arrivals/min equals `33.53 min` (simulated `33.46 min`).

## 5. Validation-gap investigation and conclusion

**Verification passed for all tested rules. Full performance validation has not passed.** Arrival takt times and physician utilization targets are reproduced closely, but Yellow and Green waiting times and queue lengths remain substantially below the published reference values.

Controlled diagnostic runs in `results/sensitivity/sensitivity_summary.csv` (10 replications per case) identify two primary structural drivers:

1. **Non-physician cubicle occupation (`misc_stay_1.50x`, `misc_stay_2.00x`):** Increasing miscellaneous cubicle stay to `1.50x` while holding physician contact times fixed preserves Yellow doctor utilization (`72%`) while increasing Yellow room occupancy (`82%`), raising Yellow waiting time from `18.74` to `71.52 min` and Green waiting time from `32.70` to `64.80 min`. At `2.00x`, Yellow cubicles near saturation (`96%`) and Yellow wait rises to `616.56 min`.
2. **Treatment-time dispersion (`treat_cv_1.00`, `treat_cv_1.50`):** Increasing service-time CV from `0.60` to `1.50` (holding means fixed) increases Yellow wait to `29.59 min` and Green wait to `46.52 min`.

Because raw patient-level diagnosis records are unavailable, parameters are not tuned artificially to force a match. The model serves as a comparative decision-support tool, with scenario conclusions qualified by the incomplete Yellow/Green waiting-time validation and calibrated treatment-time assumptions.

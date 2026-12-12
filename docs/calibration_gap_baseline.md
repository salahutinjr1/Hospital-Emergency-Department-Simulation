# Initial Baseline Run — Calibration Gap (Not Validation)

One 90-day baseline replication was executed with seed `20261210`, excluding the first 7 days from patient-level KPI summaries. The run completed successfully and processed 23,100 scheduled arrivals. It completed 23,079 patients; 21 remained in the model at the horizon.

## Initial output versus published reference targets

## Arrival-profile cross-check against published takt times

The consolidated Figure 6 rates imply average interarrival times of:

| Priority stream | Implied mean interarrival | Published database takt time |
|---|---:|---:|
| Green (including Blue) | 12.58 min | 13 min |
| Yellow | 12.04 min | 12 min |
| Orange | 70.84 min | 69 min |

This is a strong consistency check that the digitized weekly arrival profile is on the correct scale. It is not a full test of every hourly point. The simulation reports these implied takt times in its output JSON.


| KPI | Priority | Prototype output | Published target | Interpretation |
|---|---|---:|---:|---|
| Wait to first medical observation (min) | Orange | 0.05 | 8.6 | Far below target |
| Wait to first medical observation (min) | Yellow | 1.83 | 162 | Far below target |
| Wait to first medical observation (min) | Green | 30.88 | 74 | Below target |
| Average first-observation queue | Orange | 0.001 | 0.11 | Far below target |
| Average first-observation queue | Yellow | 0.155 | 10.0 | Far below target |
| Average first-observation queue | Green | 2.504 | 2.8 | Relatively close |
| Doctor utilization | Orange | 9.0% | 34% | Below target |
| Doctor utilization | Yellow | 50.8% | 74% | Below target |
| Doctor utilization | Green | 78.7% | 70% | Above target |

## Interpretation

This run proves that the event engine can execute a full 90-day replication and produce patient, queue, and resource metrics. It does **not** validate the model.

The largest limitation in this initial uncalibrated run was the provisional use of one common 60-minute treatment duration across all priority groups. The reference paper uses diagnosis- and priority-specific treatment-time distributions, which are not available in full in the published article. The model also uses a simplified representation of physician occupation during the two interventions and miscellaneous actions.

Parameters are not tuned arbitrarily to force a waiting-time match; subsequent calibration derives priority-specific means from published physician utilization targets and documents all assumptions explicitly.

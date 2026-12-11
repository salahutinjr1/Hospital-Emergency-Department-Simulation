# Experiment outputs

This folder contains the completed 30-replication experiment set for each of four scenarios (120 replications total). Every replication uses a 90-day horizon and a 7-day warm-up.

- `replications.csv`: one row per scenario-replication.
- `replications/`: individual JSON output for each replication.
- `experiment_metadata.json`: seed, horizon, warm-up, and scenario assumptions.
- `analysis/scenario_kpi_summary.csv`: means and 95% confidence intervals.
- `analysis/paired_t_tests.csv`: paired comparisons against baseline.
- `analysis/plots/`: seven charts generated from the summary table.

The paired t-test p-values are unadjusted for multiple comparisons and should be interpreted as exploratory. Scenario conclusions are conditional on the treatment-time calibration assumptions and the validation limitations in `docs/validation_report.md`.

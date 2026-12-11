from __future__ import annotations

import argparse
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent


def metric_columns(df: pd.DataFrame) -> list[str]:
    excluded = {"scenario", "replication", "seed"}
    return [c for c in df.columns if c not in excluded and pd.api.types.is_numeric_dtype(df[c])]


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    tcrit = stats.t.ppf(0.975, df=max(1, len(df) - 1))
    for scenario, group in df.groupby("scenario", sort=False):
        for metric in metric_columns(group):
            values = group[metric].dropna().astype(float).to_numpy()
            n = len(values)
            if n == 0:
                continue
            mean = float(np.mean(values))
            sd = float(np.std(values, ddof=1)) if n > 1 else 0.0
            crit = float(stats.t.ppf(0.975, n - 1)) if n > 1 else 0.0
            half = crit * sd / np.sqrt(n) if n > 1 else 0.0
            rows.append({
                "scenario": scenario,
                "metric": metric,
                "n": n,
                "mean": mean,
                "standard_deviation": sd,
                "ci95_lower": mean - half,
                "ci95_upper": mean + half,
            })
    return pd.DataFrame(rows)


def paired_tests(df: pd.DataFrame, baseline_name: str = "baseline") -> pd.DataFrame:
    baseline = df[df.scenario == baseline_name].set_index("replication")
    rows = []
    for scenario in [s for s in df.scenario.unique() if s != baseline_name]:
        treatment = df[df.scenario == scenario].set_index("replication")
        common = baseline.join(treatment, suffixes=("_base", "_scenario"), how="inner")
        for metric in metric_columns(df):
            left = common.get(f"{metric}_scenario")
            right = common.get(f"{metric}_base")
            if left is None or right is None:
                continue
            pair = pd.DataFrame({"scenario": left, "baseline": right}).dropna()
            if len(pair) < 2:
                continue
            differences = pair["scenario"].to_numpy() - pair["baseline"].to_numpy()
            n = len(differences)
            mean_diff = float(np.mean(differences))
            base_mean = float(np.mean(pair["baseline"]))
            scen_mean = float(np.mean(pair["scenario"]))
            pct_diff = (100.0 * mean_diff / base_mean) if not np.isclose(base_mean, 0.0) else float("nan")
            sd_diff = float(np.std(differences, ddof=1))
            if np.isclose(sd_diff, 0.0):
                t_stat = 0.0 if np.isclose(mean_diff, 0.0) else float("inf")
                p_value = 1.0 if np.isclose(mean_diff, 0.0) else 0.0
            else:
                test = stats.ttest_rel(pair["scenario"], pair["baseline"])
                t_stat = float(test.statistic)
                p_value = float(test.pvalue)
            half = float(stats.t.ppf(0.975, n - 1) * sd_diff / np.sqrt(n))
            rows.append({
                "scenario": scenario,
                "metric": metric,
                "n_pairs": n,
                "baseline_mean": base_mean,
                "scenario_mean": scen_mean,
                "mean_difference_scenario_minus_baseline": mean_diff,
                "pct_difference": pct_diff,
                "ci95_difference_lower": mean_diff - half,
                "ci95_difference_upper": mean_diff + half,
                "t_statistic": t_stat,
                "p_value": p_value,
            })
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze ED experiment replications")
    parser.add_argument("--input", default="results/experiments/replications.csv")
    parser.add_argument("--output-dir", default="results/experiments/analysis")
    args = parser.parse_args()

    input_path = ROOT / args.input
    output_dir = ROOT / args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(input_path)
    summary = summarize(df)
    tests = paired_tests(df)
    summary.to_csv(output_dir / "scenario_kpi_summary.csv", index=False)
    tests.to_csv(output_dir / "paired_t_tests.csv", index=False)
    print(f"Saved KPI summaries: {output_dir / 'scenario_kpi_summary.csv'}")
    print(f"Saved paired tests: {output_dir / 'paired_t_tests.csv'}")


if __name__ == "__main__":
    main()

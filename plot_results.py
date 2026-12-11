from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent


def plot_metric(summary: pd.DataFrame, metrics: list[str], title: str, ylabel: str, output: Path, scale: float = 1.0) -> None:
    scenarios = list(summary.scenario.drop_duplicates())
    fig, ax = plt.subplots(figsize=(10, 5.5))
    width = 0.8 / max(1, len(metrics))
    x_positions = list(range(len(scenarios)))
    for i, metric in enumerate(metrics):
        subset = summary[summary.metric == metric].set_index("scenario")
        means, errors = [], []
        for scenario in scenarios:
            if scenario not in subset.index:
                means.append(float("nan")); errors.append(0.0)
                continue
            row = subset.loc[scenario]
            mean = float(row["mean"]) * scale
            low = float(row["ci95_lower"]) * scale
            high = float(row["ci95_upper"]) * scale
            means.append(mean)
            errors.append(max(mean - low, high - mean))
        offsets = [x + (i - (len(metrics) - 1) / 2) * width for x in x_positions]
        ax.bar(offsets, means, width=width, yerr=errors, capsize=3, label=metric.replace("_", " "))
    ax.set_xticks(x_positions)
    ax.set_xticklabels([s.replace("_", "\n") for s in scenarios])
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", alpha=0.25)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(output, dpi=180)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Create ED scenario comparison plots")
    parser.add_argument("--summary", default="results/experiments/analysis/scenario_kpi_summary.csv")
    parser.add_argument("--output-dir", default="results/experiments/analysis/plots")
    args = parser.parse_args()

    summary = pd.read_csv(ROOT / args.summary)
    out = ROOT / args.output_dir
    out.mkdir(parents=True, exist_ok=True)

    plot_metric(summary, [f"wait_priority_{p}" for p in ["orange", "yellow", "green"]],
                "Mean wait to first medical observation by priority (95% CI)", "Minutes", out / "01_wait_by_priority.png")
    plot_metric(summary, [f"queue_priority_{p}" for p in ["orange", "yellow", "green"]],
                "Time-average first-observation queue by priority (95% CI)", "Patients", out / "02_queue_by_priority.png")
    plot_metric(summary, [f"wait_room_{r}" for r in ["orange", "yellow", "green"]],
                "Mean wait by ED treatment room (95% CI)", "Minutes", out / "03_wait_by_room.png")
    plot_metric(summary, [f"queue_room_{r}" for r in ["orange", "yellow", "green"]],
                "Time-average queue by ED treatment room (95% CI)", "Patients", out / "04_queue_by_room.png")
    plot_metric(summary, [f"util_doctor_{d}" for d in ["orange", "yellow", "green"]],
                "Medical staff utilization by team (95% CI)", "Utilization (%)", out / "05_doctor_utilization.png", scale=100.0)
    plot_metric(summary, [f"room_util_{r}" for r in ["orange", "yellow", "green"]],
                "ED treatment-place utilization (95% CI)", "Utilization (%)", out / "06_treatment_place_utilization.png", scale=100.0)
    plot_metric(summary, ["completed_total"],
                "Patients completed within the 90-day horizon (95% CI)", "Patients", out / "07_completed_patients.png")
    plot_metric(summary, [f"ed_los_priority_{p}" for p in ["orange", "yellow", "green"]],
                "ED length of stay (registration completion to medical exit, 95% CI)", "Minutes", out / "08_ed_los_by_priority.png")
    if "wait_green_fast_track" in set(summary["metric"]):
        plot_metric(
            summary[summary.scenario.isin(["baseline", "fast_track"])],
            ["wait_priority_green", "wait_green_fast_track", "wait_green_ordinary"],
            "Green waiting time: overall vs fast-track and ordinary subgroups (95% CI)",
            "Minutes",
            out / "09_fast_track_green_subgroups.png",
        )
    sens_path = ROOT / "results" / "sensitivity" / "sensitivity_summary.csv"
    if sens_path.exists():
        sens = pd.read_csv(sens_path)
        sub = sens[sens.metric.isin(["wait_priority_yellow", "wait_priority_green"])].copy()
        if not sub.empty:
            cases = list(sub.scenario.drop_duplicates())
            fig, ax = plt.subplots(figsize=(11, 6.8))
            y_pos = list(range(len(cases)))
            height = 0.38
            for i, (metric, label) in enumerate([("wait_priority_yellow", "Yellow wait (min)"), ("wait_priority_green", "Green wait (min)")]):
                part = sub[sub.metric == metric].set_index("scenario")
                vals = [float(part.loc[c, "mean"]) if c in part.index else float("nan") for c in cases]
                errs = [
                    max(float(part.loc[c, "mean"]) - float(part.loc[c, "ci95_lower"]),
                        float(part.loc[c, "ci95_upper"]) - float(part.loc[c, "mean"]))
                    if c in part.index else 0.0
                    for c in cases
                ]
                offsets = [y + (i - 0.5) * height for y in y_pos]
                ax.barh(offsets, vals, height=height, xerr=errs, capsize=2, label=label)
            ax.set_yticks(y_pos)
            ax.set_yticklabels(cases, fontsize=8)
            ax.invert_yaxis()
            ax.set_xlabel("Mean wait to first medical observation (minutes)")
            ax.set_title("Sensitivity analysis: Yellow and Green waiting times (95% CI)")
            ax.grid(axis="x", alpha=0.25)
            ax.legend(fontsize=8)
            fig.tight_layout()
            fig.savefig(out / "10_sensitivity_wait_comparison.png", dpi=180)
            plt.close(fig)
    print(f"Created plots in {out}")


if __name__ == "__main__":
    main()

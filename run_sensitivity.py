from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from analyze_experiments import summarize
from run_experiments import flatten_result
from src.ed_sim.simulator import EventGraphSimulator


def build_sensitivity_cases(cal: dict) -> list[dict]:
    base_means = cal["calibrated_total_treatment_time_mean_minutes"]
    return [
        {"group": "reference", "case": "baseline", "warmup_days": 7, "scenario": {}},
        {"group": "warmup", "case": "warmup_0d", "warmup_days": 0, "scenario": {}},
        {"group": "warmup", "case": "warmup_14d", "warmup_days": 14, "scenario": {}},
        {"group": "arrivals", "case": "arrivals_0.90x", "warmup_days": 7, "scenario": {"arrival_rate_multiplier": 0.90}},
        {"group": "arrivals", "case": "arrivals_1.10x", "warmup_days": 7, "scenario": {"arrival_rate_multiplier": 1.10}},
        {"group": "arrivals", "case": "arrivals_1.20x", "warmup_days": 7, "scenario": {"arrival_rate_multiplier": 1.20}},
        {
            "group": "treatment_mean",
            "case": "treat_mean_0.85x",
            "warmup_days": 7,
            "scenario": {"treatment_mean_minutes_by_priority": {k: v * 0.85 for k, v in base_means.items()}},
        },
        {
            "group": "treatment_mean",
            "case": "treat_mean_1.15x",
            "warmup_days": 7,
            "scenario": {"treatment_mean_minutes_by_priority": {k: v * 1.15 for k, v in base_means.items()}},
        },
        {"group": "treatment_cv", "case": "treat_cv_0.40", "warmup_days": 7, "scenario": {"treatment_time_cv": 0.40}},
        {"group": "treatment_cv", "case": "treat_cv_1.00", "warmup_days": 7, "scenario": {"treatment_time_cv": 1.00}},
        {"group": "treatment_cv", "case": "treat_cv_1.50", "warmup_days": 7, "scenario": {"treatment_time_cv": 1.50}},
        {"group": "place_blocking_diag", "case": "misc_stay_1.50x", "warmup_days": 7, "scenario": {"miscellaneous_duration_multiplier": 1.50}},
        {"group": "place_blocking_diag", "case": "misc_stay_2.00x", "warmup_days": 7, "scenario": {"miscellaneous_duration_multiplier": 2.00}},
        {
            "group": "staffing",
            "case": "extra_yellow_doc_all_shifts",
            "warmup_days": 7,
            "scenario": {"doctor_additions_day": {"yellow": 1}, "doctor_additions_night": {"yellow": 1}},
        },
        {
            "group": "staffing",
            "case": "extra_green_doc_day",
            "warmup_days": 7,
            "scenario": {"doctor_additions_day": {"green": 1}},
        },
        {
            "group": "fast_track_share",
            "case": "fast_track_25pct",
            "warmup_days": 7,
            "scenario": {"fast_track_enabled": True, "fast_track_eligible_green_fraction": 0.25},
        },
        {
            "group": "fast_track_share",
            "case": "fast_track_50pct",
            "warmup_days": 7,
            "scenario": {"fast_track_enabled": True, "fast_track_eligible_green_fraction": 0.50},
        },
        {
            "group": "fast_track_share",
            "case": "fast_track_75pct",
            "warmup_days": 7,
            "scenario": {"fast_track_enabled": True, "fast_track_eligible_green_fraction": 0.75},
        },
        {
            "group": "treatment_places",
            "case": "places_yellow_plus_4",
            "warmup_days": 7,
            "scenario": {"treatment_place_additions": {"yellow": 4}},
        },
        {
            "group": "treatment_places",
            "case": "places_yellow_plus_8",
            "warmup_days": 7,
            "scenario": {"treatment_place_additions": {"yellow": 8}},
        },
        {
            "group": "treatment_places",
            "case": "places_green_plus_6",
            "warmup_days": 7,
            "scenario": {"treatment_place_additions": {"green": 6}},
        },
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run ED sensitivity analysis experiments")
    parser.add_argument("--replications", type=int, default=10)
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--base-seed", type=int, default=20261210)
    parser.add_argument("--output-dir", type=str, default="results/sensitivity")
    parser.add_argument("--resume", action="store_true", help="Skip execution if sensitivity outputs already exist")
    args = parser.parse_args()

    cal = json.loads((ROOT / "config" / "treatment_calibration.json").read_text(encoding="utf-8"))
    cases = build_sensitivity_cases(cal)
    out_dir = ROOT / args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.resume and (out_dir / "sensitivity_summary.csv").exists() and (out_dir / "replications_sensitivity.csv").exists():
        print(f"Reusing existing sensitivity outputs in {out_dir}")
        return

    rows = []
    case_groups = {}
    for idx, spec in enumerate(cases, start=1):
        case_name = spec["case"]
        case_groups[case_name] = spec["group"]
        for rep in range(1, args.replications + 1):
            seed = args.base_seed + rep - 1
            sim = EventGraphSimulator(
                project_root=ROOT,
                seed=seed,
                horizon_days=args.days,
                warmup_days=spec["warmup_days"],
                scenario=spec["scenario"],
                debug_invariants=False,
            )
            result = sim.run()
            row = flatten_result(case_name, rep, seed, result)
            row["sensitivity_group"] = spec["group"]
            row["warmup_days"] = spec["warmup_days"]
            rows.append(row)
        print(f"[{idx}/{len(cases)}] Completed {case_name} ({args.replications} replications)", flush=True)

    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "replications_sensitivity.csv", index=False)
    summary = summarize(df)
    summary["sensitivity_group"] = summary["scenario"].map(case_groups)
    summary.to_csv(out_dir / "sensitivity_summary.csv", index=False)
    (out_dir / "sensitivity_metadata.json").write_text(
        json.dumps(
            {
                "replications_per_case": args.replications,
                "horizon_days": args.days,
                "base_seed": args.base_seed,
                "cases": cases,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Saved sensitivity analysis outputs to {out_dir}")


if __name__ == "__main__":
    main()

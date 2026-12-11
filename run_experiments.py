from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.ed_sim.simulator import EventGraphSimulator

PRIORITIES = ("orange", "yellow", "green")
ROOMS = ("orange", "yellow", "green")
DOCTORS = ("orange", "yellow", "green")


def flatten_result(scenario: str, replication: int, seed: int, result: dict) -> dict:
    censor = result.get("cohort_censoring_summary", {})
    overall = result.get("overall_cohort", {})
    row = {
        "scenario": scenario,
        "replication": replication,
        "seed": seed,
        "scheduled_arrivals": result["scheduled_arrivals"],
        "completed_total": result["patients_completed_total"],
        "completed_measurement_window": result["patients_completed_in_measurement_window"],
        "remaining_at_horizon": result["patients_remaining_at_horizon"],
        "cohort_arrivals": censor.get("cohort_arrivals"),
        "cohort_censored_waiting": censor.get("cohort_censored_waiting_first_treatment"),
        "cohort_censored_in_treatment": censor.get("cohort_censored_in_treatment"),
        "wait_registration": overall.get("mean_registration_wait_minutes"),
        "wait_triage": overall.get("mean_triage_wait_minutes"),
    }
    for priority in PRIORITIES:
        stats = result["completed_by_priority"][priority]
        row[f"completed_priority_{priority}"] = stats["completed_patients"]
        row[f"wait_eligible_priority_{priority}"] = stats.get("wait_eligible_patients")
        row[f"wait_censored_priority_{priority}"] = stats.get("wait_censored_patients")
        row[f"wait_priority_{priority}"] = stats["mean_wait_to_first_medical_observation_minutes"]
        row[f"observed_wait_priority_{priority}"] = stats.get("observed_mean_wait_to_first_medical_observation_minutes")
        row[f"ed_los_priority_{priority}"] = stats.get("mean_ed_los_minutes")
        row[f"treatment_los_priority_{priority}"] = stats.get("mean_treatment_room_los_minutes")
        row[f"total_time_priority_{priority}"] = stats["mean_total_modeled_ed_time_minutes"]
        row[f"los_priority_{priority}"] = stats.get("mean_ed_los_minutes")
        row[f"queue_priority_{priority}"] = result["time_average_queue_lengths"][f"first_{priority}"]
    for subgroup in ("green_fast_track", "green_ordinary"):
        stats = result.get("completed_by_green_subgroup", {}).get(subgroup, {})
        row[f"completed_{subgroup}"] = stats.get("completed_patients")
        row[f"wait_eligible_{subgroup}"] = stats.get("wait_eligible_patients")
        row[f"wait_censored_{subgroup}"] = stats.get("wait_censored_patients")
        row[f"wait_{subgroup}"] = stats.get("mean_wait_to_first_medical_observation_minutes")
        row[f"ed_los_{subgroup}"] = stats.get("mean_ed_los_minutes")
        row[f"queue_{subgroup}"] = result["time_average_queue_lengths"].get(f"first_{subgroup}")
    for room in ROOMS:
        stats = result["completed_by_treatment_room"][room]
        row[f"completed_room_{room}"] = stats["completed_patients"]
        row[f"wait_room_{room}"] = stats["mean_wait_to_first_medical_observation_minutes"]
        row[f"ed_los_room_{room}"] = stats.get("mean_ed_los_minutes")
        row[f"queue_room_{room}"] = result["time_average_queue_lengths"][f"first_room_{room}"]
        row[f"room_util_{room}"] = result["ed_treatment_place_utilization"][room]
    for resource in ("admin", "triage"):
        row[f"util_{resource}"] = result["resource_utilization"][resource]
    for team in DOCTORS:
        row[f"util_doctor_{team}"] = result["resource_utilization"][f"doctor_{team}"]
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description="Run 30-replication ED scenario experiments")
    parser.add_argument("--replications", type=int, default=30)
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--warmup-days", type=int, default=7)
    parser.add_argument("--base-seed", type=int, default=20261210)
    parser.add_argument("--scenario-file", type=str, default="config/scenarios.json")
    parser.add_argument("--output-dir", type=str, default="results/experiments")
    parser.add_argument("--resume", action="store_true", help="Reuse already completed replication JSON files")
    parser.add_argument("--start-rep", type=int, default=1)
    parser.add_argument("--end-rep", type=int, default=None)
    parser.add_argument("--scenario-names", type=str, default=None, help="Comma-separated scenario names to run")
    args = parser.parse_args()

    if args.replications < 2:
        raise ValueError("Use at least two replications for statistical analysis")

    scenario_path = ROOT / args.scenario_file
    scenarios = json.loads(scenario_path.read_text(encoding="utf-8"))
    if args.scenario_names:
        selected = set(args.scenario_names.split(","))
        scenarios = {k: v for k, v in scenarios.items() if k in selected}
        unknown = selected.difference(scenarios)
        if unknown:
            raise ValueError(f"Unknown scenario names: {sorted(unknown)}")
    end_rep = args.end_rep if args.end_rep is not None else args.replications
    if not 1 <= args.start_rep <= end_rep <= args.replications:
        raise ValueError("Replication range must be within 1..replications")
    output_dir = ROOT / args.output_dir
    raw_dir = output_dir / "replications"
    raw_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for scenario_name, scenario_spec in scenarios.items():
        params = scenario_spec["parameters"]
        scenario_dir = raw_dir / scenario_name
        scenario_dir.mkdir(parents=True, exist_ok=True)
        for rep in range(args.start_rep, end_rep + 1):
            seed = args.base_seed + rep - 1  # same seed per replication across scenarios
            result_path = scenario_dir / f"replication_{rep:03d}.json"
            if args.resume and result_path.exists():
                result = json.loads(result_path.read_text(encoding="utf-8"))
            else:
                sim = EventGraphSimulator(
                    project_root=ROOT,
                    seed=seed,
                    horizon_days=args.days,
                    warmup_days=args.warmup_days,
                    scenario=params,
                    debug_invariants=False,
                )
                result = sim.run()
                result["scenario"] = scenario_name
                result["replication"] = rep
                result["scenario_description"] = scenario_spec["description"]
                result_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
            rows.append(flatten_result(scenario_name, rep, seed, result))
            if rep == 1 or rep % 5 == 0 or rep == args.replications:
                print(f"{scenario_name}: completed replication {rep}/{args.replications}", flush=True)
            # Keep a recoverable table if a long experiment is interrupted.
            pd.DataFrame(rows).to_csv(output_dir / "replications_partial.csv", index=False)

    results_df = pd.DataFrame(rows)
    output_dir.mkdir(parents=True, exist_ok=True)
    results_df.to_csv(output_dir / "replications.csv", index=False)
    partial_path = output_dir / "replications_partial.csv"
    if partial_path.exists():
        partial_path.unlink()
    metadata = {
        "replications_per_scenario": args.replications,
        "horizon_days": args.days,
        "warmup_days": args.warmup_days,
        "measurement_days": args.days - args.warmup_days,
        "base_seed": args.base_seed,
        "common_random_numbers": "The same seed is used for each replication index across scenarios, preserving the same generated arrival stream.",
        "scenario_definitions": scenarios,
    }
    (output_dir / "experiment_metadata.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )
    print(f"\nSaved {len(results_df)} replication rows to {output_dir / 'replications.csv'}")


if __name__ == "__main__":
    main()

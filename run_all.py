from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def run(command: list[str]) -> None:
    print("\n$", " ".join(command), flush=True)
    subprocess.run(command, cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Rebuild all ED simulation experiment results, sensitivity analysis, and plots"
    )
    parser.add_argument("--replications", type=int, default=30)
    parser.add_argument("--sensitivity-replications", type=int, default=10)
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--warmup-days", type=int, default=7)
    parser.add_argument("--base-seed", type=int, default=20261210)
    parser.add_argument("--resume", action="store_true", help="Reuse existing replication JSON and sensitivity CSV files")
    args = parser.parse_args()

    experiment_cmd = [
        sys.executable, "run_experiments.py",
        "--replications", str(args.replications),
        "--days", str(args.days),
        "--warmup-days", str(args.warmup_days),
        "--base-seed", str(args.base_seed),
    ]
    sensitivity_cmd = [
        sys.executable, "run_sensitivity.py",
        "--replications", str(args.sensitivity_replications),
        "--days", str(args.days),
        "--base-seed", str(args.base_seed),
    ]
    if args.resume:
        experiment_cmd.append("--resume")
        sensitivity_cmd.append("--resume")

    run(experiment_cmd)
    run([sys.executable, "analyze_experiments.py"])
    run(sensitivity_cmd)
    run([sys.executable, "plot_results.py"])
    print("\nAll experiment tables, sensitivity outputs, and figures have been rebuilt.")


if __name__ == "__main__":
    main()

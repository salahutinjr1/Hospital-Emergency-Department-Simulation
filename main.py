from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.ed_sim.simulator import EventGraphSimulator


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one ED Event Graph simulation replication")
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--warmup-days", type=int, default=7)
    parser.add_argument("--seed", type=int, default=20261210)
    parser.add_argument("--extra-triage-nurses-per-shift", type=int, default=0)
    parser.add_argument("--debug-invariants", action="store_true")
    parser.add_argument("--output", type=str, default="results/smoke_run.json")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    simulator = EventGraphSimulator(
        project_root=root,
        seed=args.seed,
        horizon_days=args.days,
        warmup_days=args.warmup_days,
        scenario={"extra_triage_nurses_per_shift": args.extra_triage_nurses_per_shift},
        debug_invariants=args.debug_invariants,
    )
    result = simulator.run()
    output = root / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    print(f"\nSaved results to: {output}")


if __name__ == "__main__":
    main()

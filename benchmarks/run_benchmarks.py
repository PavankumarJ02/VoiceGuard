"""CLI runner for reproducible VoiceGuard quality & performance benchmarks.

Explicit modes:
    --output-json: writes a timestamped JSON report without requiring PostgreSQL.
    --persist: requires a configured database and persists BenchmarkRun rows.
"""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from voiceguard.db.session import get_session_factory
from voiceguard.services.benchmarking import BenchmarkRunner, persist_benchmark_run

WORKLOAD_TARGETS = {
    "smoke": 10,
    "small": 100,
    "medium": 1000,
    "stress": 5000,
    "extended": 10000,
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run VoiceGuard reproducible benchmarks.")
    parser.add_argument("--dataset", choices=["dev_v1", "holdout_v1"], default="dev_v1")
    parser.add_argument(
        "--workload",
        choices=list(WORKLOAD_TARGETS.keys()),
        default="smoke",
    )
    parser.add_argument("--output-json", type=str, default=None)
    parser.add_argument("--persist", action="store_true")
    args = parser.parse_args()

    if not args.output_json and not args.persist:
        ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        args.output_json = f"benchmarks/reports/{args.dataset}_{args.workload}_{ts}.json"

    dataset_path = Path("benchmarks/datasets") / f"{args.dataset}.json"
    dataset_items = json.loads(dataset_path.read_text(encoding="utf-8"))["items"]
    target_size = WORKLOAD_TARGETS[args.workload]
    repeat_count = max(1, (target_size + len(dataset_items) - 1) // len(dataset_items))

    runner = BenchmarkRunner()
    result = runner.run_dataset(
        dataset_path=dataset_path,
        repeat_count=repeat_count,
        used_mock_providers=True,
        notes=f"workload={args.workload}; target={target_size}; mode="
        + ("persist" if args.persist else "output-json"),
    )

    if args.persist:
        session_factory = get_session_factory()
        with session_factory() as session:
            row = persist_benchmark_run(session, result)
        print(f"mode=persist run_key={row.run_key} id={row.id}")

    if args.output_json:
        out_path = Path(args.output_json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result.to_dict(), indent=2), encoding="utf-8")
        print(f"mode=output-json path={out_path}")

    print(json.dumps(result.to_dict(), indent=2))


if __name__ == "__main__":
    main()

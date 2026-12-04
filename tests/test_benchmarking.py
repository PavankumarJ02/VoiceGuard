"""Tests for benchmark metrics, reproducibility, persistence, and dashboard integration."""

from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from voiceguard.services.benchmarking import (
    BenchmarkRunner,
    compute_classification_metrics,
    persist_benchmark_run,
)


def test_classification_metrics_return_none_when_undefined() -> None:
    p, r, f1 = compute_classification_metrics(tp=0, fp=0, tn=5, fn=0)
    assert p is None and r is None and f1 is None

    p2, r2, f1_2 = compute_classification_metrics(tp=3, fp=1, tn=4, fn=0)
    assert p2 == 0.75
    assert r2 == 1.0
    assert f1_2 == 0.8571


def test_benchmark_runner_reproducible_and_repeatable_persistence(
    client: TestClient,
    compliance_reviewer_headers: dict[str, str],
    db_session_factory: sessionmaker[Session],
) -> None:
    runner = BenchmarkRunner()
    res1 = runner.run_dataset("benchmarks/datasets/dev_v1.json", repeat_count=1)
    res2 = runner.run_dataset("benchmarks/datasets/holdout_v1.json", repeat_count=1)

    assert res1.run_key != res2.run_key
    assert res1.workload_size == 8
    assert res1.error_count == 1  # dev-008 malformed transcript
    assert res1.deterministic_metrics_json["needs_review_pairs"] == 3
    assert res1.tp > 0
    assert res1.precision is not None and res1.recall is not None and res1.f1_score is not None

    # Before persistence, dashboard reports no_runs_recorded
    empty = client.get("/api/v1/dashboard/benchmarks", headers=compliance_reviewer_headers)
    assert empty.status_code == status.HTTP_200_OK
    assert empty.json() == {"status": "no_runs_recorded", "runs": []}

    # Running same dataset twice creates two distinct historical rows
    with db_session_factory() as session:
        r_a = persist_benchmark_run(session, res1)
        res1_again = runner.run_dataset("benchmarks/datasets/dev_v1.json", repeat_count=1)
        r_b = persist_benchmark_run(session, res1_again)
        assert r_a.id != r_b.id
        assert r_a.run_key != r_b.run_key

    populated = client.get("/api/v1/dashboard/benchmarks", headers=compliance_reviewer_headers)
    assert populated.status_code == status.HTTP_200_OK
    body = populated.json()
    assert body["status"] == "ok"
    assert len(body["runs"]) == 2

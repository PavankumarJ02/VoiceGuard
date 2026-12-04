"""Reproducible evaluation & performance benchmark runner for VoiceGuard."""

import hashlib
import json
import math
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from voiceguard.models.foundation import BenchmarkRun
from voiceguard.policies.dev_samples import DEV_ONLY_SAMPLE_POLICIES
from voiceguard.schemas.calls import TranscriptSegmentInput
from voiceguard.services.deterministic_engine import DeterministicPolicyEngine

METRIC_METHODOLOGY = "per_conversation_policy_rule_excluding_needs_review_and_failed_from_tn"


def _sha256_json(data: Any) -> str:
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _percentile(sorted_values: list[float], p: float) -> float | None:
    if not sorted_values:
        return None
    idx = max(0, min(len(sorted_values) - 1, math.ceil(p * len(sorted_values)) - 1))
    return round(sorted_values[idx], 3)


def compute_classification_metrics(
    tp: int,
    fp: int,
    tn: int,
    fn: int,
) -> tuple[float | None, float | None, float | None]:
    """Compute precision, recall, and F1; return None when mathematically undefined."""
    precision = (tp / (tp + fp)) if (tp + fp) > 0 else None
    recall = (tp / (tp + fn)) if (tp + fn) > 0 else None
    if precision is not None and recall is not None and (precision + recall) > 0:
        f1: float | None = (2.0 * precision * recall) / (precision + recall)
    else:
        f1 = None
    return (
        round(precision, 4) if precision is not None else None,
        round(recall, 4) if recall is not None else None,
        round(f1, 4) if f1 is not None else None,
    )


def _collect_system_metrics() -> dict[str, Any]:
    try:
        import psutil

        proc = psutil.Process()
        return {
            "available": True,
            "cpu_percent": psutil.cpu_percent(interval=None),
            "memory_rss_mb": round(proc.memory_info().rss / (1024 * 1024), 2),
        }
    except Exception:
        return {"available": False, "cpu_percent": "unavailable", "memory_rss_mb": "unavailable"}


@dataclass
class BenchmarkExecutionResult:
    """Complete output of a BenchmarkRunner execution."""

    run_key: str
    dataset_name: str
    dataset_version: str
    dataset_hash: str
    config_hash: str
    metric_methodology: str
    workload_size: int
    provider_config_json: dict[str, Any]
    used_mock_providers: bool
    p50_latency_ms: float | None
    p95_latency_ms: float | None
    p99_latency_ms: float | None
    avg_latency_ms: float | None
    throughput_rps: float | None
    queue_wait_ms: float | None
    error_count: int
    error_rate: float
    tp: int
    fp: int
    tn: int
    fn: int
    precision: float | None
    recall: float | None
    f1_score: float | None
    deterministic_metrics_json: dict[str, Any]
    llm_metrics_json: dict[str, Any]
    system_metrics_json: dict[str, Any]
    notes: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_key": self.run_key,
            "dataset_name": self.dataset_name,
            "dataset_version": self.dataset_version,
            "dataset_hash": self.dataset_hash,
            "config_hash": self.config_hash,
            "metric_methodology": self.metric_methodology,
            "workload_size": self.workload_size,
            "provider_config_json": self.provider_config_json,
            "used_mock_providers": self.used_mock_providers,
            "p50_latency_ms": self.p50_latency_ms,
            "p95_latency_ms": self.p95_latency_ms,
            "p99_latency_ms": self.p99_latency_ms,
            "avg_latency_ms": self.avg_latency_ms,
            "throughput_rps": self.throughput_rps,
            "queue_wait_ms": self.queue_wait_ms,
            "error_count": self.error_count,
            "error_rate": self.error_rate,
            "tp": self.tp,
            "fp": self.fp,
            "tn": self.tn,
            "fn": self.fn,
            "precision": self.precision,
            "recall": self.recall,
            "f1_score": self.f1_score,
            "deterministic_metrics_json": self.deterministic_metrics_json,
            "llm_metrics_json": self.llm_metrics_json,
            "system_metrics_json": self.system_metrics_json,
            "notes": self.notes,
        }


class BenchmarkRunner:
    """Runs deterministic policy evaluation over labelled datasets & measures latency."""

    def __init__(self, policies: list[dict[str, Any]] | None = None) -> None:
        self._policies = policies or DEV_ONLY_SAMPLE_POLICIES
        self._engine = DeterministicPolicyEngine()

    def run_dataset(
        self,
        dataset_path: str | Path,
        repeat_count: int = 1,
        used_mock_providers: bool = True,
        notes: str = "",
    ) -> BenchmarkExecutionResult:
        raw_text = Path(dataset_path).read_text(encoding="utf-8")
        dataset = json.loads(raw_text)
        dataset_name = str(dataset["dataset_name"])
        dataset_version = str(dataset["dataset_version"])
        dataset_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()

        items: list[dict[str, Any]] = list(dataset["items"])
        workload_items = items * max(1, repeat_count)

        provider_cfg = {
            "deterministic_engine": "v1",
            "llm_provider": "disabled_in_deterministic_benchmark",
            "policies_count": len(self._policies),
        }
        config_hash = _sha256_json({"provider_cfg": provider_cfg, "policies": self._policies})

        all_rules = [
            (str(p["policy_key"]), str(r["rule_id"]))
            for p in self._policies
            for r in p["definition"]["rules"]
        ]

        latencies_ms: list[float] = []
        tp = fp = tn = fn = 0
        needs_review_count = 0
        eval_failed_count = 0
        error_count = 0

        wall_start = time.perf_counter()

        for item in workload_items:
            t0 = time.perf_counter()
            segments = item.get("segments", [])
            is_malformed = bool(item.get("malformed", False))

            # Validate transcript structure just like ingestion does
            valid_segments = True
            if is_malformed:
                valid_segments = False
            else:
                try:
                    for seg in segments:
                        TranscriptSegmentInput.model_validate(seg)
                except Exception:
                    valid_segments = False

            if not valid_segments:
                # Malformed transcript -> needs_review, NEVER counted as TN
                needs_review_count += len(all_rules)
                error_count += 1
                latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                continue

            expected_set = {
                (str(ev["policy_key"]), str(ev["rule_id"]))
                for ev in item.get("expected_violations", [])
            }
            detected_set: set[tuple[str, str]] = set()

            for p in self._policies:
                det_res = self._engine.evaluate(
                    policy_id=uuid.uuid4(),
                    policy_key=str(p["policy_key"]),
                    policy_version=1,
                    definition_json=p["definition"],
                    segments=segments,
                )
                for finding in det_res.findings:
                    detected_set.add((finding.policy_key, finding.rule_id))

            for pair in all_rules:
                exp = pair in expected_set
                pred = pair in detected_set
                if exp and pred:
                    tp += 1
                elif not exp and pred:
                    fp += 1
                elif exp and not pred:
                    fn += 1
                else:
                    tn += 1

            latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        wall_elapsed = max(1e-6, time.perf_counter() - wall_start)
        sorted_lat = sorted(latencies_ms)
        avg_lat = round(sum(sorted_lat) / len(sorted_lat), 3) if sorted_lat else None
        throughput = round(len(workload_items) / wall_elapsed, 2)
        precision, recall, f1 = compute_classification_metrics(tp, fp, tn, fn)
        error_rate = round(error_count / max(1, len(workload_items)), 4)

        ts_compact = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        run_key = f"{dataset_name}:{dataset_version}:{ts_compact}:{uuid.uuid4().hex[:8]}"

        det_metrics = {
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
            "precision": precision,
            "recall": recall,
            "f1_score": f1,
            "needs_review_pairs": needs_review_count,
            "evaluation_failed_pairs": eval_failed_count,
        }
        llm_metrics = {
            "enabled": False,
            "note": "LLM metrics tracked separately; not executed in deterministic benchmark.",
        }

        return BenchmarkExecutionResult(
            run_key=run_key,
            dataset_name=dataset_name,
            dataset_version=dataset_version,
            dataset_hash=dataset_hash,
            config_hash=config_hash,
            metric_methodology=METRIC_METHODOLOGY,
            workload_size=len(workload_items),
            provider_config_json=provider_cfg,
            used_mock_providers=used_mock_providers,
            p50_latency_ms=_percentile(sorted_lat, 0.50),
            p95_latency_ms=_percentile(sorted_lat, 0.95),
            p99_latency_ms=_percentile(sorted_lat, 0.99),
            avg_latency_ms=avg_lat,
            throughput_rps=throughput,
            queue_wait_ms=None,
            error_count=error_count,
            error_rate=error_rate,
            tp=tp,
            fp=fp,
            tn=tn,
            fn=fn,
            precision=precision,
            recall=recall,
            f1_score=f1,
            deterministic_metrics_json=det_metrics,
            llm_metrics_json=llm_metrics,
            system_metrics_json=_collect_system_metrics(),
            notes=notes,
        )


def persist_benchmark_run(session: Session, result: BenchmarkExecutionResult) -> BenchmarkRun:
    """Persist an actual BenchmarkRunner result into PostgreSQL."""
    row = BenchmarkRun(
        id=uuid.uuid4(),
        run_key=result.run_key,
        dataset_name=result.dataset_name,
        dataset_version=result.dataset_version,
        dataset_hash=result.dataset_hash,
        config_hash=result.config_hash,
        metric_methodology=result.metric_methodology,
        workload_size=result.workload_size,
        provider_config_json=result.provider_config_json,
        used_mock_providers=result.used_mock_providers,
        p50_latency_ms=result.p50_latency_ms,
        p95_latency_ms=result.p95_latency_ms,
        p99_latency_ms=result.p99_latency_ms,
        avg_latency_ms=result.avg_latency_ms,
        throughput_rps=result.throughput_rps,
        queue_wait_ms=result.queue_wait_ms,
        error_count=result.error_count,
        error_rate=result.error_rate,
        tp=result.tp,
        fp=result.fp,
        tn=result.tn,
        fn=result.fn,
        precision=result.precision,
        recall=result.recall,
        f1_score=result.f1_score,
        deterministic_metrics_json=result.deterministic_metrics_json,
        llm_metrics_json=result.llm_metrics_json,
        system_metrics_json=result.system_metrics_json,
        notes=result.notes,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row

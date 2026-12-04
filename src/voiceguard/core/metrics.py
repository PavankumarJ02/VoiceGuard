"""OpenTelemetry metrics with strict low-cardinality, PII-free label hygiene."""

from typing import Any

from opentelemetry import metrics
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader, PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource

_ALLOWED_LABEL_KEYS = frozenset(
    {"route", "method", "status_code", "job_type", "severity", "outcome", "source_type"}
)

_in_memory_reader: InMemoryMetricReader | None = None
_configured = False


def sanitize_metric_attributes(attributes: dict[str, Any] | None) -> dict[str, str | int]:
    """Keep only allowlisted, low-cardinality operational attributes."""
    if not attributes:
        return {}
    clean: dict[str, str | int] = {}
    for key, val in attributes.items():
        if key in _ALLOWED_LABEL_KEYS and isinstance(val, str | int):
            clean[key] = val
    return clean


def configure_metrics(
    service_name: str,
    enabled: bool = True,
    otlp_endpoint: str | None = None,
) -> InMemoryMetricReader | None:
    """Configure OpenTelemetry MeterProvider (OTLP HTTP if endpoint set, else in-memory)."""
    global _in_memory_reader, _configured
    if not enabled:
        return None
    if _configured:
        return _in_memory_reader

    resource = Resource.create({"service.name": service_name})
    readers = []
    _in_memory_reader = InMemoryMetricReader()
    readers.append(_in_memory_reader)

    if otlp_endpoint:
        endpoint = otlp_endpoint.rstrip("/")
        exporter = OTLPMetricExporter(endpoint=f"{endpoint}/v1/metrics")
        readers.append(PeriodicExportingMetricReader(exporter))

    provider = MeterProvider(resource=resource, metric_readers=readers)
    metrics.set_meter_provider(provider)
    _configured = True
    return _in_memory_reader


def get_in_memory_metric_reader() -> InMemoryMetricReader | None:
    """Return the active in-memory metric reader for tests and diagnostics."""
    return _in_memory_reader


def _meter() -> metrics.Meter:
    return metrics.get_meter("voiceguard.observability")


def record_ingestion_latency(ms: float, attributes: dict[str, Any] | None = None) -> None:
    _meter().create_histogram("voiceguard.ingestion.latency_ms").record(
        ms, attributes=sanitize_metric_attributes(attributes)
    )


def record_transcription_latency(ms: float, attributes: dict[str, Any] | None = None) -> None:
    _meter().create_histogram("voiceguard.transcription.latency_ms").record(
        ms, attributes=sanitize_metric_attributes(attributes)
    )


def record_evaluation_latency(ms: float, attributes: dict[str, Any] | None = None) -> None:
    _meter().create_histogram("voiceguard.evaluation.latency_ms").record(
        ms, attributes=sanitize_metric_attributes(attributes)
    )


def record_queue_wait(ms: float, attributes: dict[str, Any] | None = None) -> None:
    _meter().create_histogram("voiceguard.queue.wait_ms").record(
        ms, attributes=sanitize_metric_attributes(attributes)
    )


def increment_job_failure(attributes: dict[str, Any] | None = None) -> None:
    _meter().create_counter("voiceguard.jobs.failures").add(
        1, attributes=sanitize_metric_attributes(attributes)
    )


def increment_job_retry(attributes: dict[str, Any] | None = None) -> None:
    _meter().create_counter("voiceguard.jobs.retries").add(
        1, attributes=sanitize_metric_attributes(attributes)
    )


def increment_policy_finding(attributes: dict[str, Any] | None = None) -> None:
    _meter().create_counter("voiceguard.policy.findings").add(
        1, attributes=sanitize_metric_attributes(attributes)
    )


def increment_http_request(attributes: dict[str, Any] | None = None) -> None:
    _meter().create_counter("voiceguard.http.requests").add(
        1, attributes=sanitize_metric_attributes(attributes)
    )


def increment_http_error(attributes: dict[str, Any] | None = None) -> None:
    _meter().create_counter("voiceguard.http.errors").add(
        1, attributes=sanitize_metric_attributes(attributes)
    )

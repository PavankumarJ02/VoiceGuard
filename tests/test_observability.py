"""Tests for OpenTelemetry metric recording and strict PII-free label hygiene."""

from voiceguard.core.metrics import (
    configure_metrics,
    record_evaluation_latency,
    record_ingestion_latency,
    sanitize_metric_attributes,
)


def test_metric_attribute_sanitizer_strips_sensitive_and_high_cardinality_keys() -> None:
    clean = sanitize_metric_attributes(
        {
            "route": "/api/v1/calls",
            "method": "POST",
            "status_code": 201,
            "transcript": "secret conversation",
            "api_key": "secret-key",
            "customer_reference": "cust-123",
            "storage_key": "uuid/file.wav",
            "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
        }
    )
    assert clean == {"route": "/api/v1/calls", "method": "POST", "status_code": 201}


def test_in_memory_metrics_work_without_collector() -> None:
    reader = configure_metrics("voiceguard-test", enabled=True, otlp_endpoint=None)
    assert reader is not None
    record_ingestion_latency(12.5, {"route": "/api/v1/calls", "status_code": 201})
    record_evaluation_latency(4.2, {"outcome": "flagged"})
    data = reader.get_metrics_data()
    assert data is not None

"""Locust load-test scenarios for VoiceGuard ingestion.

Usage (against a running API):
    set VOICEGUARD_LOAD_API_KEY=<key>
    locust -f benchmarks/locustfile.py --host http://localhost:8000 --headless -u 5 -r 1 -t 10s
"""

import itertools
import os
import uuid
from datetime import UTC, datetime

from locust import HttpUser, between, task

_RUN_PREFIX = uuid.uuid4().hex[:8]
_COUNTER = itertools.count(1)


class VoiceGuardIngestionUser(HttpUser):
    """Simulates idempotent-safe call ingestion load."""

    wait_time = between(0.1, 0.5)

    def on_start(self) -> None:
        self.api_key = os.environ.get("VOICEGUARD_LOAD_API_KEY", "").strip()
        if not self.api_key:
            self.environment.process_exit_code = 1
            if self.environment.runner is not None:
                self.environment.runner.quit()
            raise RuntimeError("VOICEGUARD_LOAD_API_KEY must be set for Locust load tests.")

    @task
    def ingest_transcript_call(self) -> None:
        if not self.api_key:
            raise RuntimeError("VOICEGUARD_LOAD_API_KEY is missing.")
        seq = next(_COUNTER)
        ext_id = f"vg-load-{_RUN_PREFIX}-{seq}"
        idem_key = f"idem-load-{_RUN_PREFIX}-{seq}"
        self.client.post(
            "/api/v1/calls",
            headers={
                "X-API-Key": self.api_key,
                "Idempotency-Key": idem_key,
            },
            timeout=10.0,
            json={
                "external_call_id": ext_id,
                "agent_id": "load-agent-1",
                "conversation_timestamp": datetime.now(UTC).isoformat(),
                "source_type": "transcript",
                "language": "en",
                "transcript": {
                    "language": "en",
                    "segments": [
                        {
                            "speaker": "agent",
                            "start_ms": 0,
                            "end_ms": 1000,
                            "text": "Hello, this call may be recorded for quality.",
                        }
                    ],
                },
            },
        )

from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.logging import LoggingInstrumentor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.telemetry import setup_telemetry


def test_disabled_without_endpoint(monkeypatch):
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    assert setup_telemetry(FastAPI()) is None


def test_spans_are_created():
    test_app = FastAPI()

    @test_app.get("/ping")
    def ping():
        return {"ok": True}

    exporter = InMemorySpanExporter()
    provider = setup_telemetry(test_app, exporter=exporter)
    try:
        TestClient(test_app).get("/ping")
        provider.force_flush()
        names = [span.name for span in exporter.get_finished_spans()]
        assert "GET /ping" in names
    finally:
        FastAPIInstrumentor.uninstrument_app(test_app)
        LoggingInstrumentor().uninstrument()
        provider.shutdown()

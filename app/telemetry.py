"""Трассировка OpenTelemetry. Включается, только если задан OTEL_EXPORTER_OTLP_ENDPOINT."""
import logging
import os


def setup_telemetry(app, exporter=None):
    """Включает трассировку и возвращает TracerProvider (или None, если она выключена)."""
    if exporter is None and not os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return None

    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.instrumentation.logging import LoggingInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    resource = Resource.create(
        {
            "service.name": os.getenv("OTEL_SERVICE_NAME", "ci-demo"),
            "service.version": os.getenv("APP_VERSION", "dev"),
        }
    )
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(exporter or OTLPSpanExporter()))

    FastAPIInstrumentor.instrument_app(
        app, tracer_provider=provider, excluded_urls="/health,/metrics"
    )
    # формат логов с trace_id=...: по нему Grafana строит ссылку из лога на трейс
    LoggingInstrumentor().instrument(set_logging_format=True)
    logging.getLogger().setLevel(logging.INFO)
    return provider

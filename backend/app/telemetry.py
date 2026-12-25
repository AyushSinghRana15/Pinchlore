"""Measurements and traces. They carry IDs and timings, never chats, recipes or keys."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi import FastAPI
from opentelemetry import context, metrics, propagate, trace
from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.logs import set_logger_provider
from opentelemetry.sdk.logs import LoggerProvider
from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

tracer = trace.get_tracer("pinchlore")
_meter = metrics.get_meter("pinchlore")

ai_cost = _meter.create_counter("pinchlore.ai.cost", unit="usd", description="What AI calls cost")
ai_seconds = _meter.create_histogram("pinchlore.ai.duration", unit="s", description="How long AI calls take")
video_seconds = _meter.create_histogram("pinchlore.video.processing", unit="s", description="How long preparing a recording takes")
recipes_done = _meter.create_counter("pinchlore.recipes.finished", description="Recipes saved to a library")
questions_closed = _meter.create_counter("pinchlore.questions.closed", description="Questions answered or skipped")
steps_failed = _meter.create_counter("pinchlore.steps.failed", description="Workflow steps that failed and will be retried")
outbox_waiting = _meter.create_gauge("pinchlore.outbox.waiting", description="Announcements not yet handed to Temporal")


def start(service: str, endpoint: str) -> None:
    """Sends measurements to the collector at endpoint. Does nothing when there is none."""
    if not endpoint:
        return
    about = Resource.create({"service.name": f"pinchlore-{service}"})
    tracing = TracerProvider(resource=about)
    tracing.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(f"{endpoint}/v1/traces")))
    trace.set_tracer_provider(tracing)
    reader = PeriodicExportingMetricReader(OTLPMetricExporter(f"{endpoint}/v1/metrics"), export_interval_millis=15_000)
    metrics.set_meter_provider(MeterProvider([reader], resource=about))
    # Growth is only visible from a known start, and in a small app the first recipe matters.
    recipes_done.add(0)
    for how in ("answered", "skipped"):
        questions_closed.add(0, {"how": how})
    for kind in ("route", "study", "answer", "compare", "translate", "speech"):
        ai_cost.add(0, {"kind": kind})
    logs = LoggerProvider(resource=about)
    logs.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter(f"{endpoint}/v1/logs")))
    set_logger_provider(logs)
    for name in ("app", "uvicorn.error"):
        logging.getLogger(name).addHandler(LoggingHandler(level=logging.INFO, logger_provider=logs))


def _forget_visitor(span: trace.Span, scope: dict[str, Any]) -> None:
    """A search is part of the address, and an address says who is visiting. Neither is recorded."""
    path = scope.get("path", "")
    for key in ("http.url", "http.target", "url.full"):
        span.set_attribute(key, path)
    for key in ("url.query", "net.peer.ip", "client.address", "http.user_agent", "user_agent.original"):
        span.set_attribute(key, "")


def watch(app: FastAPI) -> None:
    FastAPIInstrumentor.instrument_app(app, excluded_urls="api/health,api/events", server_request_hook=_forget_visitor)


def trace_parent() -> str:
    """Lets work that starts later, in another process, join this trace."""
    carrier: dict[str, str] = {}
    propagate.inject(carrier)
    return carrier.get("traceparent", "")


@contextmanager
def continuing(parent: str) -> Iterator[None]:
    token = context.attach(propagate.extract({"traceparent": parent} if parent else {}))
    try:
        yield
    finally:
        context.detach(token)

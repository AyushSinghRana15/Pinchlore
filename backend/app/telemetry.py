"""Measurements and traces. They carry IDs and timings, never chats, recipes or keys."""

from opentelemetry import metrics, trace

tracer = trace.get_tracer("pinchlore")
_meter = metrics.get_meter("pinchlore")

ai_cost = _meter.create_counter("pinchlore.ai.cost", unit="usd", description="What AI calls cost")
ai_seconds = _meter.create_histogram("pinchlore.ai.duration", unit="s", description="How long AI calls take")
video_seconds = _meter.create_histogram("pinchlore.video.processing", unit="s", description="How long preparing a recording takes")
recipes_done = _meter.create_counter("pinchlore.recipes.finished", description="Recipes saved to a library")
questions_closed = _meter.create_counter("pinchlore.questions.closed", description="Questions answered or skipped")
steps_failed = _meter.create_counter("pinchlore.steps.failed", description="Workflow steps that failed and will be retried")
outbox_waiting = _meter.create_gauge("pinchlore.outbox.waiting", description="Announcements not yet handed to Temporal")

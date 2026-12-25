"""Keeps family words out of Temporal's history and the logs when a step fails."""

import logging
from typing import Any

from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.worker import ActivityInboundInterceptor, ExecuteActivityInput, Interceptor

from .telemetry import steps_failed

log = logging.getLogger(__name__)


class _Quiet(ActivityInboundInterceptor):
    async def execute_activity(self, input: ExecuteActivityInput) -> Any:
        try:
            return await super().execute_activity(input)
        except Exception as error:  # noqa: BLE001 - rethrown below without its message
            kind, step = type(error).__name__, activity.info().activity_type
            steps_failed.add(1, {"step": step})
            log.warning("Step %s failed: %s", step, kind)
        # Raised outside the handler, so the original error isn't attached as its cause.
        raise ApplicationError(f"{step} failed", type=kind)


class QuietErrors(Interceptor):
    def intercept_activity(self, next: ActivityInboundInterceptor) -> ActivityInboundInterceptor:
        return _Quiet(super().intercept_activity(next))

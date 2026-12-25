"""Order, waiting and retries. Workflows carry IDs only: Temporal keeps their history."""

from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from .agent import Agent, MemberRef, RequestRef

QUEUE = "agent"
SILENCE = timedelta(days=14)
QUICK = {"start_to_close_timeout": timedelta(seconds=30)}
# Try a few times, tell the person, then keep trying for as long as it takes.
FEW = RetryPolicy(maximum_attempts=4)
PATIENT = RetryPolicy(initial_interval=timedelta(minutes=1), maximum_interval=timedelta(minutes=30))
THINKING = timedelta(minutes=5)


class Pokes:
    """Counts "look again" signals. The database holds what actually changed."""

    def __init__(self) -> None:
        self.count = 0

    @workflow.signal
    def poke(self) -> None:
        self.count += 1


@workflow.defn
class Conversation(Pokes):
    """One per member: handles their messages in order, one at a time."""

    @workflow.run
    async def run(self, ref: MemberRef) -> None:
        seen = -1
        while seen != self.count:
            seen = self.count
            while await self._one(ref):
                pass

    async def _one(self, ref: MemberRef) -> bool:
        try:
            return await workflow.execute_activity(
                Agent.handle_next, ref, start_to_close_timeout=THINKING, retry_policy=FEW)  # type: ignore[arg-type]
        except ActivityError:
            await workflow.execute_activity(Agent.apologise, ref, **QUICK)  # type: ignore[call-overload]
            return await workflow.execute_activity(
                Agent.handle_next, ref, start_to_close_timeout=THINKING, retry_policy=PATIENT)  # type: ignore[arg-type]


@workflow.defn
class RelativeInbox(Pokes):
    """One per relative: they are only ever asked one thing at a time."""

    @workflow.run
    async def run(self, ref: MemberRef) -> None:
        seen = -1
        while seen != self.count:
            seen = self.count
            while request := await workflow.execute_activity(Agent.next_request, ref, **QUICK):  # type: ignore[call-overload]
                await workflow.execute_child_workflow(
                    Request.run, RequestRef(ref.family_id, request), id=f"request-{request}")


@workflow.defn
class Request(Pokes):
    """A recipe or a single question: ask, wait for days if needed, study, and ask again or finish."""

    @workflow.run
    async def run(self, ref: RequestRef) -> str:
        seen = self.count
        state: str = await workflow.execute_activity(Agent.open_request, ref, start_to_close_timeout=THINKING)  # type: ignore[arg-type]
        while True:
            if state in ("waiting_video", "asking"):
                await self._wait(ref, seen)
            elif state == "studying":
                await self._study(ref)
            else:
                return state
            seen = self.count
            state = await workflow.execute_activity(Agent.request_state, ref, **QUICK)  # type: ignore[call-overload]

    async def _wait(self, ref: RequestRef, seen: int) -> None:
        async def heard(limit: timedelta) -> bool:
            try:
                await workflow.wait_condition(lambda: self.count != seen, timeout=limit)
                return True
            except TimeoutError:
                return False

        seconds: float = await workflow.execute_activity(Agent.reminder_wait, ref, **QUICK)  # type: ignore[call-overload]
        if await heard(timedelta(seconds=seconds)):
            return
        await workflow.execute_activity(Agent.remind, ref, **QUICK)  # type: ignore[call-overload]
        if not await heard(SILENCE):
            await workflow.execute_activity(Agent.expire, ref, **QUICK)  # type: ignore[call-overload]

    async def _study(self, ref: RequestRef) -> None:
        try:
            await workflow.execute_activity(Agent.study, ref, start_to_close_timeout=THINKING, retry_policy=FEW)  # type: ignore[arg-type]
        except ActivityError:
            await workflow.execute_activity(Agent.trouble, ref, **QUICK)  # type: ignore[call-overload]
            await workflow.execute_activity(Agent.study, ref, start_to_close_timeout=THINKING, retry_policy=PATIENT)  # type: ignore[arg-type]

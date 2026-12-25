"""Order, waiting and retries. Workflows carry IDs only: Temporal keeps their history."""

from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from .agent import Agent, MemberRef, RecordingRef, RequestRef
    from .push import Notifier, PushRef
    from .recordings import FilesRef, Recordings

QUEUE = "agent"
MEDIA_QUEUE = "media"  # heavy work, so a long video can't hold up anyone's chat
SILENCE = timedelta(days=14)
QUICK: dict[str, Any] = {"start_to_close_timeout": timedelta(seconds=30)}
THINKING: dict[str, Any] = {"start_to_close_timeout": timedelta(minutes=5)}
MEDIA: dict[str, Any] = {
    "task_queue": MEDIA_QUEUE, "start_to_close_timeout": timedelta(hours=1), "heartbeat_timeout": timedelta(minutes=1),
}
FEW = RetryPolicy(maximum_attempts=4)
PATIENT = RetryPolicy(initial_interval=timedelta(minutes=1), maximum_interval=timedelta(minutes=30))


async def do(step: Any, ref: Any, **options: Any) -> Any:
    return await workflow.execute_activity(step, ref, **options)


async def persist(step: Any, ref: Any, sorry: Any, sorry_ref: Any, options: dict[str, Any]) -> Any:
    """Tries a few times, tells the person once, then keeps trying for as long as it takes."""
    try:
        return await do(step, ref, retry_policy=FEW, **options)
    except ActivityError:
        await do(sorry, sorry_ref, **QUICK)
        return await do(step, ref, retry_policy=PATIENT, **options)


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
            while (result := await persist(Agent.handle_next, ref, Agent.apologise, ref, THINKING)) != "none":
                if result == "voice":
                    await persist(Recordings.hear, ref, Agent.apologise, ref, MEDIA)


@workflow.defn
class RelativeInbox(Pokes):
    """One per relative: they are only ever asked one thing at a time."""

    @workflow.run
    async def run(self, ref: MemberRef) -> None:
        seen = -1
        while seen != self.count:
            seen = self.count
            while request := await do(Agent.next_request, ref, **QUICK):
                await workflow.execute_child_workflow(
                    Request.run, RequestRef(ref.family_id, request), id=f"request-{request}")


@workflow.defn
class Request(Pokes):
    """A recipe or a single question: ask, wait for days if needed, study, and ask again or finish."""

    @workflow.run
    async def run(self, ref: RequestRef) -> str:
        seen = self.count
        state: str = await do(Agent.open_request, ref, **THINKING)
        while True:
            if state in ("waiting_video", "asking"):
                await self._wait(ref, seen)
            elif state == "processing":
                await do(Agent.acknowledge, ref, **QUICK)
                await persist(Recordings.process_lesson, ref, Agent.trouble, ref, MEDIA)
            elif state == "studying":
                await persist(Agent.study, ref, Agent.trouble, ref, THINKING)
            else:
                return state
            seen = self.count
            state = await do(Agent.request_state, ref, **QUICK)

    async def _wait(self, ref: RequestRef, seen: int) -> None:
        async def heard(limit: timedelta) -> bool:
            try:
                await workflow.wait_condition(lambda: self.count != seen, timeout=limit)
                return True
            except TimeoutError:
                return False

        seconds: float = await do(Agent.reminder_wait, ref, **QUICK)
        if await heard(timedelta(seconds=seconds)):
            return
        await do(Agent.remind, ref, **QUICK)
        if not await heard(SILENCE):
            await do(Agent.expire, ref, **QUICK)


@workflow.defn
class Attempt:
    """Someone filmed their own try: prepare it, then compare it with the relative's video."""

    @workflow.run
    async def run(self, ref: RecordingRef) -> None:
        me = MemberRef(ref.family_id, ref.member_id)
        if await persist(Recordings.process_attempt, ref, Agent.apologise, me, MEDIA):
            await persist(Agent.compare, ref, Agent.apologise, me, THINKING)


@workflow.defn
class Notify:
    @workflow.run
    async def run(self, ref: PushRef) -> None:
        await do(Notifier.notify, ref, retry_policy=FEW, **THINKING)


@workflow.defn
class RemoveFiles:
    """Deleting is finished only when the files are gone, so this never gives up."""

    @workflow.run
    async def run(self, ref: FilesRef) -> None:
        await do(
            Recordings.remove_files, ref, task_queue=MEDIA_QUEUE, retry_policy=PATIENT, **THINKING)

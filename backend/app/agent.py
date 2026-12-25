"""What each family's agent does. Every step here is one Temporal activity.

The database is the truth: workflows only decide when to run a step again. Each step reads,
then asks the AI, then writes in one transaction, so repeating a step after a crash is safe.
Code, not the AI, decides who is messaged and what is shared.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Row
from sqlalchemy.ext.asyncio import AsyncConnection
from temporalio import activity

from .brain import (
    Answer,
    Answered,
    AnswerInput,
    Brain,
    CompareInput,
    Frame,
    Guide,
    Line,
    Pending,
    Person,
    Route,
    RouteInput,
    Said,
    SavedGuide,
    StudyInput,
    to_check,
)
from .db import Database, one, rows, run, the
from .live import changed
from .media import Storage
from .openrouter import paying
from .outbox import emit
from .phrases import Phrasebook
from .telemetry import questions_closed, recipes_done

MAX_QUESTIONS = 5
OPEN = "('waiting_video', 'processing', 'studying', 'asking')"
ENDED = "('done', 'declined', 'expired')"
MEMBERS = "SELECT id, name, relation, language, timezone FROM members ORDER BY created_at, id"
DAY_STARTS, DAY_ENDS = time(9), time(20)


@dataclass(frozen=True)
class MemberRef:
    family_id: str
    member_id: str


@dataclass(frozen=True)
class RecordingRef:
    family_id: str
    member_id: str
    recording_id: str


@dataclass(frozen=True)
class RequestRef:
    family_id: str
    request_id: str


def person(m: Row[Any]) -> Person:
    return Person(id=str(m.id), name=m.name, relation=m.relation, language=m.language)


def next_reminder(now: datetime) -> datetime:
    """A day from now, moved to daytime if that would be at night. Takes and returns local time."""
    at = now + timedelta(days=1)
    if at.time() < DAY_STARTS:
        return at.replace(hour=DAY_STARTS.hour, minute=0)
    if at.time() >= DAY_ENDS:
        return (at + timedelta(days=1)).replace(hour=DAY_STARTS.hour, minute=0)
    return at


class Desk:
    """One transaction for one family, with ways to write to its members."""

    def __init__(self, conn: AsyncConnection, family_id: UUID, members: Sequence[Row[Any]], book: Phrasebook) -> None:
        self.conn, self.family_id, self.book = conn, family_id, book
        self.members = {m.id: m for m in members}

    def name(self, member_id: UUID) -> str:
        return str(self.members[member_id].name)

    async def post(
        self, to: UUID, body: str, *, recipe: UUID | None = None, card: bool = False, question: UUID | None = None
    ) -> None:
        found = await the(
            self.conn, """INSERT INTO messages (family_id, member_id, sender, body, recipe_id, card, question_id)
                          VALUES (:f, :m, 'agent', :b, :r, :c, :q) RETURNING id""",
            f=self.family_id, m=to, b=body[:8000], r=recipe, c=card, q=question,
        )
        await changed(self.conn, to)
        await emit(self.conn, self.family_id, "push", member_id=to, ref=found.id)

    async def say(self, to: UUID, key: str, *, recipe: UUID | None = None, card: bool = False, **values: object) -> None:
        await self.post(to, self.book.say(self.members[to].language, key, **values), recipe=recipe, card=card)

    async def close(self, request_id: UUID, state: str) -> None:
        await run(self.conn, "UPDATE requests SET state = :s, closed_at = now() WHERE id = :r", s=state, r=request_id)

    async def askers(self, request: Row[Any]) -> list[UUID]:
        found = await rows(self.conn, "SELECT member_id FROM request_askers WHERE request_id = :r", r=request.id)
        return [x.member_id for x in found if x.member_id != request.teacher_id]


REQUEST = """SELECT q.id, q.recipe_id, q.teacher_id, q.kind, q.state, r.dish, r.notes, r.published_at
             FROM requests q JOIN recipes r ON r.id = q.recipe_id"""


class Agent:
    def __init__(self, db: Database, brain: Brain, storage: Storage, book: Phrasebook) -> None:
        self.db, self.brain, self.storage, self.book = db, brain, storage, book

    async def _members(self, conn: AsyncConnection) -> Sequence[Row[Any]]:
        return await rows(conn, MEMBERS)

    # ---- messages ----

    @activity.defn
    async def handle_next(self, ref: MemberRef) -> str:
        """Handles this member's oldest waiting message.

        Returns "done", "none" when nothing waits, or "voice" when it must be turned into words first.
        """
        family_id, me = UUID(ref.family_id), UUID(ref.member_id)
        await self._welcome(family_id, me)
        async with self.db.family(family_id) as conn:
            message = await one(conn, """SELECT m.id, m.body, c.state AS voice FROM messages m
                LEFT JOIN recordings c ON c.id = m.recording_id
                WHERE m.member_id = :m AND m.sender = 'member' AND m.handled_at IS NULL ORDER BY m.id LIMIT 1""", m=me)
            if message is None:
                return "none"
            if message.voice == "uploaded":
                return "voice"
            members = await self._members(conn)
            given, qa = await self._scene(conn, members, me, message)
        answer: Answer | None = None
        with paying(family_id):
            route = await self.brain.route(given)
            if route.kind == "guide_question" and route.guide_id in qa:
                guide, answered, teacher = qa[route.guide_id]
                answer = await self.brain.answer(AnswerInput(
                    question=message.body, guide=guide, qa=answered, asker=given.member, teacher=teacher))
            await self.book.load({m.language for m in members})
        async with self.db.family(family_id) as conn:
            if await run(conn, "UPDATE messages SET handled_at = now() WHERE id = :i AND handled_at IS NULL", i=message.id):
                await self._act(Desk(conn, family_id, members, self.book), me, message.body, route, answer)
        return "done"

    async def _welcome(self, family_id: UUID, me: UUID) -> None:
        """Greets someone new in their own language. The API has already greeted people who use English."""
        new = """SELECT m.name, f.name AS family, f.agent_name FROM members m, families f WHERE m.id = :m
                 AND NOT EXISTS (SELECT 1 FROM messages x WHERE x.member_id = m.id AND x.sender = 'agent')"""
        async with self.db.family(family_id) as conn:
            if not await one(conn, new, m=me):
                return
            members = await self._members(conn)
        with paying(family_id):
            await self.book.load({m.language for m in members})
        async with self.db.family(family_id) as conn:
            if who := await one(conn, new, m=me):
                await Desk(conn, family_id, members, self.book).say(
                    me, "welcome", name=who.name, agent=who.agent_name, family=who.family)

    async def _scene(
        self, conn: AsyncConnection, members: Sequence[Row[Any]], me: UUID, message: Row[Any]
    ) -> tuple[RouteInput, dict[str, tuple[Guide, list[Answered], Person]]]:
        people = {m.id: person(m) for m in members}
        family = await the(conn, "SELECT agent_name FROM families")
        recent = await rows(conn, """SELECT sender, body FROM messages WHERE member_id = :m AND id < :i
                                     ORDER BY id DESC LIMIT 10""", m=me, i=message.id)
        task = await one(conn, f"{REQUEST} WHERE q.teacher_id = :m AND q.state IN {OPEN}", m=me)
        pending = None
        if task:
            asked = await one(conn, """SELECT body FROM questions WHERE request_id = :r AND sent_at IS NOT NULL
                                       AND answered_at IS NULL""", r=task.id)
            waiting = {"waiting_video": "video", "asking": "answer"}.get(task.state, "nothing")
            pending = Pending.model_validate({"dish": task.dish, "waiting_for": waiting, "question": asked.body if asked else None})
        saved = await rows(conn, """
            SELECT r.id, r.dish, r.teacher_id, v.guide FROM recipes r
            JOIN LATERAL (SELECT guide FROM recipe_versions WHERE recipe_id = r.id ORDER BY id DESC LIMIT 1) v ON true
            WHERE r.published_at IS NOT NULL ORDER BY r.published_at DESC LIMIT 200""")
        answered = await rows(conn, "SELECT recipe_id, body, answer FROM questions WHERE answer IS NOT NULL ORDER BY answered_at")
        known = {
            str(r.id): (
                Guide.model_validate(r.guide),
                [Answered(question=a.body, answer=a.answer) for a in answered if a.recipe_id == r.id],
                people[r.teacher_id],
            ) for r in saved
        }
        return RouteInput(
            agent=family.agent_name, member=people[me], members=list(people.values()), text=message.body,
            recent=[Line(sender=x.sender, text=x.body) for x in reversed(recent)], pending=pending,
            guides=[SavedGuide(id=str(r.id), dish=r.dish, title=known[str(r.id)][0].title, teacher=known[str(r.id)][2].name)
                    for r in saved],
        ), known

    async def _act(self, desk: Desk, me: UUID, text: str, route: Route, answer: Answer | None) -> None:
        conn = desk.conn
        task = await one(conn, f"{REQUEST} WHERE q.teacher_id = :m AND q.state IN {OPEN} FOR UPDATE OF q", m=me)
        if task and route.kind in ("reply_to_pending", "decline_pending", "later"):
            return await self._reply(desk, me, task, text, route)
        saved = await one(conn, """SELECT r.id, r.teacher_id, v.guide->>'title' AS title FROM recipes r
            JOIN LATERAL (SELECT guide FROM recipe_versions WHERE recipe_id = r.id ORDER BY id DESC LIMIT 1) v ON true
            WHERE r.id::text = :g AND r.published_at IS NOT NULL""", g=route.guide_id or "")
        if saved and route.kind == "guide_question" and answer:
            return await self._guide_question(desk, me, saved, answer)
        if route.kind == "recipe_request" and route.dish:
            if saved:
                return await desk.say(me, "have_it", title=saved.title, recipe=saved.id, card=True)
            teacher = next((m for m in desk.members if str(m) == route.member_id), None)
            if teacher:
                return await self._request(desk, me, teacher, route.dish.strip()[:120])
        await desk.post(me, route.reply or 'Tell me a dish and who makes it, like "Asha\'s dal recipe".')

    async def _reply(self, desk: Desk, me: UUID, task: Row[Any], text: str, route: Route) -> None:
        conn = desk.conn
        if route.kind == "later":
            await desk.post(me, route.reply or "No rush at all.")
        elif task.state == "asking":
            skipped = route.kind == "decline_pending"
            asked = await one(conn, """UPDATE questions SET answer = :a, skipped = :s, answered_at = now()
                WHERE request_id = :r AND sent_at IS NOT NULL AND answered_at IS NULL RETURNING asked_by""",
                a=None if skipped else text, s=skipped, r=task.id)
            questions_closed.add(1, {"how": "skipped" if skipped else "answered"})
            if skipped and task.kind == "question":
                await desk.close(task.id, "declined")
                await desk.say(me, "declined")
                if asked and asked.asked_by:
                    await desk.say(asked.asked_by, "declined_question", name=desk.name(me), recipe=task.recipe_id)
            else:
                await run(conn, "UPDATE requests SET state = 'studying' WHERE id = :r", r=task.id)
        elif route.kind == "decline_pending" and task.state == "waiting_video":
            await desk.close(task.id, "declined")
            await desk.say(me, "declined")
            for asker in await desk.askers(task):
                await desk.say(asker, "declined_asker", name=desk.name(me), dish=task.dish)
        else:  # the recipe in words, or something to add while the video is being studied
            await run(conn, "UPDATE recipes SET notes = concat_ws(E'\\n', nullif(notes, ''), CAST(:t AS text)) WHERE id = :r",
                      t=text, r=task.recipe_id)
            if task.state == "waiting_video":
                await run(conn, "UPDATE requests SET state = 'studying' WHERE id = :r", r=task.id)
        await emit(conn, desk.family_id, "reply", ref=task.id)

    async def _request(self, desk: Desk, asker: UUID, teacher: UUID, dish: str) -> None:
        conn = desk.conn
        await run(conn, """INSERT INTO recipes (family_id, teacher_id, dish) VALUES (:f, :t, :d)
                           ON CONFLICT (teacher_id, lower(dish)) DO NOTHING""", f=desk.family_id, t=teacher, d=dish)
        recipe = await the(conn, """SELECT id, dish, published_at,
                (SELECT guide->>'title' FROM recipe_versions v WHERE v.recipe_id = r.id ORDER BY v.id DESC LIMIT 1) AS title
            FROM recipes r WHERE teacher_id = :t AND lower(dish) = lower(:d) FOR UPDATE""", t=teacher, d=dish)
        if recipe.published_at:
            return await desk.say(asker, "have_it", title=recipe.title, recipe=recipe.id, card=True)
        request = await one(conn, f"SELECT id FROM requests WHERE recipe_id = :r AND kind = 'recipe' AND state NOT IN {ENDED}",
                            r=recipe.id)
        if asker != teacher:
            await desk.say(asker, "already_asked" if request else "will_ask", name=desk.name(teacher), dish=recipe.dish)
        if request is None:
            request = await the(conn, """INSERT INTO requests (family_id, recipe_id, teacher_id, kind)
                                         VALUES (:f, :r, :t, 'recipe') RETURNING id""", f=desk.family_id, r=recipe.id, t=teacher)
            await emit(conn, desk.family_id, "request", member_id=teacher)
        await run(conn, """INSERT INTO request_askers (request_id, member_id, family_id) VALUES (:r, :m, :f)
                           ON CONFLICT DO NOTHING""", r=request.id, m=asker, f=desk.family_id)

    async def _guide_question(self, desk: Desk, asker: UUID, recipe: Row[Any], answer: Answer) -> None:
        if answer.answer:
            return await desk.post(asker, answer.answer, recipe=recipe.id)
        if asker == recipe.teacher_id:
            return await desk.say(asker, "not_in_recipe", recipe=recipe.id)
        await self.ask_teacher(desk, recipe.id, recipe.teacher_id, asker, answer.question_for_teacher)
        await desk.say(asker, "passing_on", name=desk.name(recipe.teacher_id), recipe=recipe.id)

    @staticmethod
    async def ask_teacher(desk: Desk, recipe: UUID, teacher: UUID, asker: UUID, body: str, **clip: object) -> None:
        """Queues a family member's question for the person who made the recipe."""
        request = await the(desk.conn, """INSERT INTO requests (family_id, recipe_id, teacher_id, kind)
                                          VALUES (:f, :r, :t, 'question') RETURNING id""", f=desk.family_id, r=recipe, t=teacher)
        await run(desk.conn, "INSERT INTO request_askers (request_id, member_id, family_id) VALUES (:r, :m, :f)",
                  r=request.id, m=asker, f=desk.family_id)
        await run(desk.conn, """INSERT INTO questions (family_id, recipe_id, request_id, body, asked_by, attempt_id, attempt_seconds,
                                                       lesson_seconds) VALUES (:f, :r, :q, :b, :a, :attempt, :at, :lesson)""",
                  f=desk.family_id, r=recipe, q=request.id, b=body, a=asker,
                  attempt=clip.get("attempt"), at=clip.get("at"), lesson=clip.get("lesson"))
        await emit(desk.conn, desk.family_id, "request", member_id=teacher)

    @activity.defn
    async def apologise(self, ref: MemberRef) -> None:
        async with self.db.family(UUID(ref.family_id)) as conn:
            desk = Desk(conn, UUID(ref.family_id), await self._members(conn), self.book)
            await desk.say(UUID(ref.member_id), "trouble")

    # ---- requests ----

    @activity.defn
    async def next_request(self, ref: MemberRef) -> str | None:
        """What to ask this relative next: anything already open first, then quick questions, then new recipes."""
        async with self.db.family(UUID(ref.family_id)) as conn:
            found = await one(conn, f"""SELECT id FROM requests WHERE teacher_id = :m AND state NOT IN {ENDED}
                ORDER BY state = 'queued', kind = 'recipe', created_at, id LIMIT 1""", m=UUID(ref.member_id))
            return str(found.id) if found else None

    async def _lock(self, conn: AsyncConnection, ref: RequestRef) -> Row[Any] | None:
        return await one(conn, f"{REQUEST} WHERE q.id = :r FOR UPDATE OF q", r=UUID(ref.request_id))

    @activity.defn
    async def request_state(self, ref: RequestRef) -> str:
        async with self.db.family(UUID(ref.family_id)) as conn:
            found = await one(conn, "SELECT state FROM requests WHERE id = :r", r=UUID(ref.request_id))
            return str(found.state) if found else "gone"

    @activity.defn
    async def open_request(self, ref: RequestRef) -> str:
        """Asks the relative for the first time."""
        family_id = UUID(ref.family_id)
        async with self.db.family(family_id) as conn:
            members = await self._members(conn)
        with paying(family_id):
            await self.book.load({m.language for m in members})
        async with self.db.family(family_id) as conn:
            desk = Desk(conn, family_id, members, self.book)
            task = await self._lock(conn, ref)
            if task is None or task.state != "queued":
                return str(task.state) if task else "gone"
            state = "asking" if task.kind == "question" else "waiting_video"
            await run(conn, "UPDATE requests SET state = :s WHERE id = :r", s=state, r=task.id)
            if task.kind == "question":
                asked = await the(conn, "UPDATE questions SET sent_at = now() WHERE request_id = :r RETURNING id, body", r=task.id)
                await desk.post(task.teacher_id, asked.body, recipe=task.recipe_id, question=asked.id)
                return state
            names = ", ".join(desk.name(a) for a in await desk.askers(task))
            if names:
                await desk.say(task.teacher_id, "ask_video", names=names, dish=task.dish, recipe=task.recipe_id)
            else:
                await desk.say(task.teacher_id, "ask_video_self", dish=task.dish, recipe=task.recipe_id)
            return state

    @activity.defn
    async def reminder_wait(self, ref: RequestRef) -> float:
        """Seconds until one gentle reminder, in the relative's own daytime."""
        async with self.db.family(UUID(ref.family_id)) as conn:
            found = await one(conn, "SELECT m.timezone FROM requests q JOIN members m ON m.id = q.teacher_id WHERE q.id = :r",
                              r=UUID(ref.request_id))
        now = datetime.now(ZoneInfo(found.timezone if found else "UTC"))
        return (next_reminder(now) - now).total_seconds()

    @activity.defn
    async def remind(self, ref: RequestRef) -> None:
        await self._nudge(ref, expire=False)

    @activity.defn
    async def expire(self, ref: RequestRef) -> None:
        """After two weeks of silence, stop waiting so other requests can go ahead."""
        await self._nudge(ref, expire=True)

    async def _nudge(self, ref: RequestRef, *, expire: bool) -> None:
        family_id = UUID(ref.family_id)
        async with self.db.family(family_id) as conn:
            task = await self._lock(conn, ref)
            if task is None or task.state not in ("waiting_video", "asking"):
                return
            desk = Desk(conn, family_id, await self._members(conn), self.book)
            if not expire:
                key = "remind_question" if task.state == "asking" else "remind_video"
                return await desk.say(task.teacher_id, key, dish=task.dish, recipe=task.recipe_id)
            await desk.close(task.id, "expired")
            for asker in await desk.askers(task):
                await desk.say(asker, "expired", name=desk.name(task.teacher_id), dish=task.dish)

    @activity.defn
    async def trouble(self, ref: RequestRef) -> None:
        async with self.db.family(UUID(ref.family_id)) as conn:
            task = await self._lock(conn, ref)
            if task:
                desk = Desk(conn, UUID(ref.family_id), await self._members(conn), self.book)
                await desk.say(task.teacher_id, "trouble")

    @activity.defn
    async def acknowledge(self, ref: RequestRef) -> None:
        async with self.db.family(UUID(ref.family_id)) as conn:
            task = await self._lock(conn, ref)
            if task:
                desk = Desk(conn, UUID(ref.family_id), await self._members(conn), self.book)
                await desk.say(task.teacher_id, "video_received", recipe=task.recipe_id)

    def _pictures(self, family_id: UUID, recording_id: UUID) -> list[Frame]:
        return [Frame(seconds=at, jpeg=p.read_bytes()) for at, p in self.storage.frames(family_id, recording_id)]

    @activity.defn
    async def study(self, ref: RequestRef) -> str:
        """Writes or improves the recipe, then asks one more question or finishes."""
        family_id = UUID(ref.family_id)
        async with self.db.family(family_id) as conn:
            task = await self._lock(conn, ref)
            if task is None or task.state != "studying":
                return str(task.state) if task else "gone"
            members = await self._members(conn)
            people = {m.id: person(m) for m in members}
            teacher = people[task.teacher_id]
            asked = await rows(conn, """SELECT id, request_id, body, answer, asked_by FROM questions
                                        WHERE recipe_id = :r AND answered_at IS NOT NULL ORDER BY answered_at""", r=task.recipe_id)
            previous = await one(conn, "SELECT id, guide FROM recipe_versions WHERE recipe_id = :r ORDER BY id DESC LIMIT 1",
                                 r=task.recipe_id)
            # Amounts the teacher saved by hand are confirmed, so they are never flagged again.
            confirmed = await one(conn, """SELECT guide::text AS words FROM recipe_versions WHERE recipe_id = :r
                                           AND edited_by IS NOT NULL ORDER BY id DESC LIMIT 1""", r=task.recipe_id)
            askers = await Desk(conn, family_id, members, self.book).askers(task)
            lesson = await one(conn, """SELECT id, transcript FROM recordings WHERE recipe_id = :r AND kind = 'lesson'
                                        AND state = 'ready' ORDER BY created_at DESC LIMIT 1""", r=task.recipe_id)
        follow_up = task.kind == "question"
        transcript = [Said.model_validate(x) for x in lesson.transcript] if lesson else []
        # A follow-up improves the finished recipe, so the pictures aren't needed again.
        frames = self._pictures(family_id, lesson.id) if lesson and not follow_up else []
        # A finished recipe stays in the language it was written in.
        reader = people[askers[0]] if askers else teacher
        qa = [Answered(question=q.body, answer=q.answer or "(preferred not to answer)") for q in asked]
        left = 0 if follow_up else max(0, MAX_QUESTIONS - sum(q.request_id == task.id for q in asked))
        old = Guide.model_validate(previous.guide) if previous else None
        latest = asked[-1] if asked else None
        answer = latest.answer if latest else None
        with paying(family_id, task.recipe_id):
            result = await self.brain.study(StudyInput(
                dish=task.dish, teacher=teacher, guide_language="the same language as previous" if follow_up else reader.language,
                notes=task.notes, transcript=transcript, frames=frames, qa=qa, previous=old, questions_left=left))
            if follow_up and answer and reader.language.lower() != teacher.language.lower():
                answer = (await self.brain.translate({"answer": answer}, reader.language)).get("answer", answer)
            await self.book.load({m.language for m in members})

        said = " ".join([task.notes, *(s.text for s in transcript), *(x.answer for x in qa), confirmed.words if confirmed else ""])
        guide = result.guide.model_dump(mode="json") | {"check": to_check(result.guide, said)}
        async with self.db.family(family_id) as conn:
            now = await self._lock(conn, ref)
            if now is None or now.state != "studying":
                return str(now.state) if now else "gone"
            if now.notes != task.notes:  # they added something while the AI was working
                return "studying"
            newest = await one(conn, "SELECT max(id) AS id FROM recipe_versions WHERE recipe_id = :r", r=task.recipe_id)
            if newest and newest.id != (previous.id if previous else None):  # the teacher corrected it meanwhile
                return "studying"
            desk = Desk(conn, family_id, members, self.book)
            reason = f"{teacher.name} answered: {latest.body}" if latest else "First version"
            await self._save(conn, family_id, task.recipe_id, guide, reason)
            if result.question and left > 0:
                asked_now = await the(conn, """INSERT INTO questions (family_id, recipe_id, request_id, body, sent_at)
                    VALUES (:f, :r, :q, :b, now()) RETURNING id""", f=family_id, r=task.recipe_id, q=task.id, b=result.question)
                await run(conn, "UPDATE requests SET state = 'asking' WHERE id = :r", r=task.id)
                await desk.post(task.teacher_id, result.question, recipe=task.recipe_id, question=asked_now.id)
                return "asking"
            await desk.close(task.id, "done")
            if follow_up and latest and latest.asked_by:
                await desk.say(task.teacher_id, "thanks_answer", name=desk.name(latest.asked_by), recipe=task.recipe_id)
                await desk.say(latest.asked_by, "answer", name=teacher.name, answer=answer or "", recipe=task.recipe_id, card=True)
                return "done"
            await run(conn, "UPDATE recipes SET published_at = coalesce(published_at, now()) WHERE id = :r", r=task.recipe_id)
            recipes_done.add(1)
            await desk.say(task.teacher_id, "saved", title=result.guide.title, recipe=task.recipe_id, card=True)
            for asker in askers:
                await desk.say(asker, "ready", name=teacher.name, title=result.guide.title, recipe=task.recipe_id, card=True)
            return "done"

    @staticmethod
    async def _save(conn: AsyncConnection, family_id: UUID, recipe_id: UUID, guide: dict[str, Any], reason: str) -> None:
        await run(conn, "INSERT INTO recipe_versions (family_id, recipe_id, guide, reason) VALUES (:f, :r, CAST(:g AS jsonb), :w)",
                  f=family_id, r=recipe_id, g=json.dumps(guide, ensure_ascii=False), w=reason[:500])

    @activity.defn
    async def compare(self, ref: RecordingRef) -> None:
        """Looks for what a learner did differently. The learner decides what is worth asking about."""
        family_id = UUID(ref.family_id)
        async with self.db.family(family_id) as conn:
            tried = await one(conn, """SELECT c.id, c.member_id, c.recipe_id, c.transcript, r.dish, r.teacher_id, v.guide,
                    (SELECT id FROM recordings l WHERE l.recipe_id = r.id AND l.kind = 'lesson' AND l.state = 'ready'
                     ORDER BY created_at DESC LIMIT 1) AS lesson
                FROM recordings c JOIN recipes r ON r.id = c.recipe_id
                JOIN LATERAL (SELECT guide FROM recipe_versions WHERE recipe_id = r.id ORDER BY id DESC LIMIT 1) v ON true
                WHERE c.id = :c AND c.state = 'ready' AND c.differences IS NULL""", c=UUID(ref.recording_id))
            if tried is None:
                return
            members = await self._members(conn)
            answers = await rows(conn, "SELECT body, answer FROM questions WHERE recipe_id = :r AND answer IS NOT NULL",
                                 r=tried.recipe_id)
        people = {m.id: person(m) for m in members}
        noticed: list[dict[str, Any]] = []
        with paying(family_id, tried.recipe_id):
            await self.book.load({m.language for m in members})
            if tried.lesson:
                found = await self.brain.compare(CompareInput(
                    dish=tried.dish, learner=people[tried.member_id], teacher=people[tried.teacher_id],
                    guide=Guide.model_validate(tried.guide), qa=[Answered(question=a.body, answer=a.answer) for a in answers],
                    lesson=self._pictures(family_id, tried.lesson), attempt=self._pictures(family_id, tried.id),
                    attempt_said=[Said.model_validate(x) for x in tried.transcript]))
                noticed = [d.model_dump() for d in found.differences[:4]]
        key = "attempt_unseen" if not tried.lesson else "attempt_ready" if noticed else "attempt_same"
        async with self.db.family(family_id) as conn:
            if await run(conn, "UPDATE recordings SET differences = CAST(:d AS jsonb) WHERE id = :c AND differences IS NULL",
                         d=json.dumps(noticed, ensure_ascii=False), c=tried.id):
                desk = Desk(conn, family_id, members, self.book)
                await desk.say(tried.member_id, key, dish=tried.dish, name=people[tried.teacher_id].name,
                               recipe=tried.recipe_id, card=True)

    def steps(self) -> list[Any]:
        return [self.handle_next, self.apologise, self.next_request, self.request_state, self.open_request, self.acknowledge,
                self.reminder_wait, self.remind, self.expire, self.trouble, self.study, self.compare]

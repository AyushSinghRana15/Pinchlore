"""The AI part. It understands messages, studies recordings and suggests questions.

It cannot send messages or read the database: agent.py does that, with checked values.
"""

import re
import unicodedata
from typing import Literal, Protocol

from pydantic import BaseModel


class Ingredient(BaseModel):
    name: str
    amount: str | None


class Step(BaseModel):
    text: str
    done_when: str | None
    video_seconds: float | None


class Guide(BaseModel):
    title: str
    summary: str
    ingredients: list[Ingredient]
    tools: list[str]
    steps: list[Step]
    tips: list[str]
    not_known: list[str]


class Person(BaseModel):
    id: str
    name: str
    relation: str
    language: str


class Line(BaseModel):
    sender: str
    text: str


class Pending(BaseModel):
    dish: str
    waiting_for: Literal["video", "answer", "nothing"]
    question: str | None


class SavedGuide(BaseModel):
    id: str
    dish: str
    title: str
    teacher: str


class RouteInput(BaseModel):
    agent: str
    member: Person
    members: list[Person]
    text: str
    recent: list[Line]
    pending: Pending | None
    guides: list[SavedGuide]


class Route(BaseModel):
    kind: Literal["recipe_request", "guide_question", "reply_to_pending", "decline_pending", "later", "other"]
    dish: str | None
    member_id: str | None
    guide_id: str | None
    reply: str


class Answered(BaseModel):
    question: str
    answer: str


class Said(BaseModel):
    seconds: float
    text: str


class Frame(BaseModel):
    seconds: float
    jpeg: bytes


class StudyInput(BaseModel):
    dish: str
    teacher: Person
    guide_language: str
    notes: str
    transcript: list[Said]
    frames: list[Frame]
    qa: list[Answered]
    previous: Guide | None
    questions_left: int


class Study(BaseModel):
    guide: Guide
    question: str | None


class AnswerInput(BaseModel):
    question: str
    guide: Guide
    qa: list[Answered]
    asker: Person
    teacher: Person


class Answer(BaseModel):
    answer: str | None
    question_for_teacher: str


class CompareInput(BaseModel):
    dish: str
    learner: Person
    teacher: Person
    guide: Guide
    qa: list[Answered]
    lesson: list[Frame]
    attempt: list[Frame]
    attempt_said: list[Said]


class Difference(BaseModel):
    title: str
    theirs: str
    yours: str
    lesson_seconds: float | None
    attempt_seconds: float | None
    question_for_teacher: str


class Comparison(BaseModel):
    summary: str
    differences: list[Difference]


class Speech(Protocol):
    async def transcribe(self, parts: list[tuple[float, bytes]]) -> list[Said]: ...


class Brain(Protocol):
    async def route(self, given: RouteInput) -> Route: ...
    async def study(self, given: StudyInput) -> Study: ...
    async def answer(self, given: AnswerInput) -> Answer: ...
    async def compare(self, given: CompareInput) -> Comparison: ...
    async def translate(self, texts: dict[str, str], language: str) -> dict[str, str]: ...


NUMBER = re.compile(r"\d+(?:[.,/]\d+)?")
WORDS = {w: str(n) for n, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve".split(), start=1)} | {"half": "1/2", "quarter": "1/4"}


def numbers(text: str) -> set[str]:
    digits = "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in text)
    return set(NUMBER.findall(digits)) | {WORDS[w] for w in re.findall(r"[a-z]+", digits.lower()) if w in WORDS}


def to_check(guide: Guide, said: str) -> list[str]:
    """Lines with a number the teacher never said or typed, so a person should confirm them."""
    known = numbers(said)
    lines = [f"{i.name}: {i.amount}" for i in guide.ingredients if i.amount]
    lines += [t for s in guide.steps for t in (s.text, s.done_when) if t]
    lines += guide.tips
    # Only digits count as a claim here: "one pot" in a step is ordinary language.
    return [line for line in lines if any(n not in known for n in numbers(re.sub(r"[A-Za-z]+", " ", line)))]


FILLER = set("i id i'd want to learn love make cook teach me how the a for recipe from please can you get my does do of would like"
             .split())


class ScriptedBrain:
    """Free and offline, for tests and practice. It does not look at videos."""

    async def route(self, given: RouteInput) -> Route:
        said = given.text.lower()

        def result(kind: str, **more: str | None) -> Route:
            return Route.model_validate({"kind": kind, "dish": None, "member_id": None, "guide_id": None, "reply": "", **more})

        guide = next((g for g in given.guides if g.dish.lower() in said), None)
        about_recipe = "recipe" in said
        if guide and not about_recipe and re.search(r"\?|\b(how|what|why|when)\b", said):
            return result("guide_question", guide_id=guide.id)
        if given.pending and not about_recipe:
            if re.match(r"(no|no thanks|i'd rather not)\b", said):
                return result("decline_pending")
            if re.search(r"\b(later|tomorrow|busy)\b", said):
                return result("later", reply="No rush at all. It'll be here when you're ready.")
            return result("reply_to_pending")
        if about_recipe or re.search(r"\b(make|cook|teach|learn)\b", said):
            others = [m for m in given.members if m.id != given.member.id]
            who = next((m for m in others if m.name.lower() in said or (m.relation and m.relation.lower() in said)), None)
            dish = re.sub(r"['’]s\b|[?.!,]", "", said)
            for m in given.members:
                dish = dish.replace(m.name.lower(), " ").replace(m.relation.lower() or m.name.lower(), " ")
            dish = " ".join(w for w in dish.split() if w not in FILLER)
            if dish:
                return result(
                    "recipe_request", dish=dish, member_id=who.id if who else None, guide_id=guide.id if guide else None,
                    reply=f"Who in the family makes {dish}? Tell me the dish and their name together.",
                )
        return result("other", reply='Tell me a dish and who makes it, like "Asha\'s dal recipe".')

    async def study(self, given: StudyInput) -> Study:
        if given.previous and not given.questions_left and given.qa:  # a finished recipe only gains the new answer
            tips = [*given.previous.tips, given.qa[-1].answer]
            return Study(question=None, guide=given.previous.model_copy(update={"tips": tips}))
        asked = {x.question: x.answer for x in given.qa}
        ready = "How can you tell when it's ready? What do you look for?"
        script = [f"How much of the main ingredient do you use for your {given.dish}? A handful or a cup is fine.", ready]
        question = next((q for q in script if q not in asked), None) if given.questions_left else None
        words = given.notes or " ".join(s.text for s in given.transcript) or "Follow the video."
        return Study(question=question, guide=Guide(
            title=f"{given.teacher.name}'s {given.dish}", summary="Practice recipe: the video was not studied.",
            ingredients=[], tools=[],
            steps=[Step(text=words, done_when=asked.get(ready), video_seconds=given.frames[0].seconds if given.frames else None)],
            tips=[x.answer for x in given.qa if x.question != ready], not_known=["Ingredients"],
        ))

    async def answer(self, given: AnswerInput) -> Answer:
        known = next((x.answer for x in given.qa if given.question in x.question), None)
        return Answer(answer=known, question_for_teacher=f"{given.asker.name} asks: {given.question}")

    async def translate(self, texts: dict[str, str], language: str) -> dict[str, str]:
        return texts

    async def compare(self, given: CompareInput) -> Comparison:
        def late(frames: list[Frame]) -> float | None:
            return frames[len(frames) * 3 // 4].seconds if frames else None

        return Comparison(summary="Practice mode: the videos were not compared.", differences=[Difference(
            title="Colour of the onions", theirs="They look brown.", yours="They look pale.",
            lesson_seconds=late(given.lesson), attempt_seconds=late(given.attempt),
            question_for_teacher=f"{given.learner.name} tried your {given.dish}, and the onions stayed pale. Does that matter?",
        )])


class ScriptedSpeech:
    """Hears the same words every time."""

    words = "Practice recording"

    async def transcribe(self, parts: list[tuple[float, bytes]]) -> list[Said]:
        return [Said(seconds=start, text=self.words) for start, _ in parts]

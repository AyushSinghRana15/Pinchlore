"""Fixed wording. Each language is translated once, as templates, so no family details are sent."""

import logging
import string

from .brain import Brain

log = logging.getLogger(__name__)

ENGLISH = {
    "welcome": "Hi {name}, I'm {agent}, the AI helper for the {family} family. I help everyone learn each other's recipes. "
               "This chat is just between you and me.",
    "ask_video": "{names} would love to learn your {dish}. Next time you make it, could you film it and send it to me here? "
                 "Just your hands and the pan is fine, and talk as you go if you like. You can also tell me in words. "
                 "If you'd rather not, that's fine too.",
    "ask_video_self": "I'd love to save your {dish}. Next time you make it, film it and send it to me here, or tell me in words.",
    "will_ask": "Lovely choice. I'll ask {name} and send you the recipe when it's ready.",
    "already_asked": "I've already asked {name} about {dish}. I'll send it to you too.",
    "have_it": "We already have this one. Here's {title}.",
    "video_received": "Got it, thank you. Let me watch it properly.",
    "saved": "That's everything, thank you. {title} is saved in the family library. Please check I got it right.",
    "ready": "{name} shared it! Here's {title}.",
    "declined": "Of course, no problem at all.",
    "declined_asker": "{name} would rather not share {dish} right now.",
    "declined_question": "{name} would rather not answer that one, so I've left the recipe as it is.",
    "thanks_answer": "Thank you. I've told {name} and added it to the recipe.",
    "answer": "{name} answered: “{answer}” I've added it to the recipe.",
    "not_in_recipe": "That isn't in the recipe yet. You can add it by editing the recipe.",
    "passing_on": "The recipe doesn't say, so I'll ask {name} and let you know.",
    "remind_video": "No hurry, just a reminder about your {dish} video. I won't ask again.",
    "remind_question": "Whenever you have a minute, I still have one question about your {dish}.",
    "expired": "{name} hasn't had the chance to help with {dish} yet. You can ask me again any time.",
    "trouble": "I'm having trouble at the moment. I've kept what you sent and I'll keep trying.",
    "bad_video": "I couldn't open that file as a video. Could you try sending it again?",
    "long_video": "That video is over {minutes} minutes. Could you send a shorter one?",
    "attempt_ready": "I watched your {dish}. I noticed something you may want to ask {name} about. Have a look and choose.",
    "attempt_same": "I watched your {dish} and it looks very close to how {name} makes it. Nicely done.",
    "attempt_unseen": "I couldn't compare your {dish}, because {name} explained it in words and there's no video to compare with. "
                      "You can still ask me anything about it.",
    "notify": "You have a new message.",
    "bad_voice": "I couldn't make out that voice message. Could you try again, or type it?",
}


def fields(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


class Phrasebook:
    def __init__(self, brain: Brain) -> None:
        self._brain = brain
        self._books: dict[str, dict[str, str]] = {"english": ENGLISH}

    @classmethod
    def english(cls) -> "Phrasebook":
        """For places that only write words someone else already chose."""
        from .brain import ScriptedBrain

        return cls(ScriptedBrain())

    async def load(self, languages: set[str]) -> None:
        for language in {x.strip().lower() for x in languages} - self._books.keys():
            try:
                book: dict[str, str] = {}
                for _ in range(2):
                    # A line that lost a placeholder would drop a name or dish, so it is asked for once more.
                    if missing := {k: v for k, v in ENGLISH.items() if k not in book}:
                        found = await self._brain.translate(missing, language)
                        book |= {k: found[k] for k, v in missing.items() if k in found and fields(found[k]) == fields(v)}
                if lost := len(ENGLISH) - len(book):
                    log.warning("Kept %d lines in English", lost)
                self._books[language] = ENGLISH | book
            except Exception as error:  # noqa: BLE001 - English is better than silence
                log.warning("Could not translate the fixed wording: %s", type(error).__name__)

    def say(self, language: str, key: str, **values: object) -> str:
        return self._books.get(language.strip().lower(), ENGLISH)[key].format(**values)

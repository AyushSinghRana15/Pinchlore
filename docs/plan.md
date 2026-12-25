# Pinchlore: project plan

> Written before building. For what exists now, see the [README](../README.md) and [tech sheet](tech-sheet.md). The open question is still the one below: does it help with real cooking videos?

Last updated: 2026-12-25.

## What it is

Learn a relative's skill by trying it, with their help, even when you live apart.

Film a relative making a dish. Then film yourself making it. The app finds where your attempt differed, and sends the relative one or two short questions about the differences that matter. Their voice answer improves the guide for you and everyone else in the family.

**The unique part is this loop:** the learner's mistakes decide what to ask the expert. People can't list everything they know, but they can usually explain it when they see someone do it differently.

> Example: your onions are pale at the point where hers are brown. She gets both clips and one question: "Does this matter?" She replies, "Yes, wait until the edges go dark, or it tastes raw." That becomes part of the guide.

**First user:** an adult who wants to learn a parent's or grandparent's dish. They do the set-up. The relative only cooks, talks and answers voice questions.

**Start with cooking.** It is common, easy to film, and has a clear test: did the dish come out right? Avoid medical, electrical and other dangerous skills at first.

## The family agent

Each family has its own agent. It works between family members so nobody has to organise a call.

1. Someone asks the agent for a dish.
2. If the family already has the guide, they get it immediately.
3. If not, the agent asks the relative for a video.
4. It studies the video and asks about what is missing, **one question at a time**, as a normal chat.
5. It writes the guide and sends it to whoever asked.
6. If someone later asks something the guide can't answer, the agent asks the relative and adds the answer. Nobody has to ask that question again.

**How it behaves**

- It talks naturally, but always says it is the family's AI helper. It never poses as a person or speaks as a relative.
- A relative can say no, "later" or "I don't know." It sends one reminder at most.
- It asks at most 5 questions per dish.
- Code decides who can be messaged and what can be shared. The AI only understands messages, studies videos and suggests questions.

**Isolation:** every record belongs to one family, and the database itself blocks access from any other. An agent can only reach its own family's recipes, chats and videos. Each member has a private link and a private chat. A video is visible only to the person who sent it until the guide is finished.

## Why not just make a video call?

For one dish, once, with a relative who is free, **a video call is better.** It is warmer and immediate, and the app should not compete with that.

The agent is for what a call does badly:

| Video call | Family agent |
|---|---|
| Both people must be free together | Each person replies when they can |
| You must know what to ask | It looks for what was left out |
| Usually leaves nothing behind | Leaves a guide with the video |
| Every child and cousin asks again | Answered once, for the whole family |
| Only works while the person is there to answer | The knowledge stays |

The second row matters most. In a small study of surgeons teaching a procedure, they described 44% of the steps unprompted and 66% when prompted ([Academic Medicine, 2014](https://pubmed.ncbi.nlm.nih.gov/24667500/)). That is surgery, not cooking, and only three surgeons, so Milestone 0 must test whether it holds here.

**In one line:** a call helps you cook it tonight; the agent makes sure the family can always cook it.

Later, the agent could join a family's own call, with everyone's consent, and make the guide from that.

## What already exists (web search, 2026-12-25)

| Part | Already done by |
|---|---|
| Video to recipe | Many apps, including CookGuru |
| Camera feedback while cooking | Sotto Chef, Pan AI |
| Comparing a learner's video with an instructor's | SAMI |
| Turning a worker's video into instructions | Integuide, for industry |
| Recording family life stories | Memoir and others |
| **Learner's differences become questions to their own relative, and the answers update the guide** | **No match found** |

Video comparison alone is therefore not the selling point. The search was limited, so repeat it before launch.

## How it works

1. **Capture:** upload the relative's video. The app drafts a guide and asks up to 3 questions about obvious gaps.
2. **Try:** the learner follows the guide and films their attempt.
3. **Compare:** the app matches the two videos step by step and lists visible or spoken differences in order, timing, amount and appearance.
4. **Ask:** the learner picks up to 2 differences. The relative gets a link with both clips and answers by voice, with no account needed.
5. **Improve:** the answer is added to the guide as "must do," "her preference" or "doesn't matter."
6. **Repeat:** the next attempt, or the next family member, starts from the better guide.

**Rules**

- The app never invents an amount, time or temperature. Each one comes from a video or an answer, or is marked "not known."
- The app reports differences. The relative decides whether they are mistakes.
- The app never imitates the relative's voice or answers on their behalf.
- It asks about taste, smell and texture, since video can't show them.

## First version

| Included | Left out for now |
|---|---|
| Upload videos, up to 20 minutes each | Live coaching while cooking |
| Two languages, chosen after the trial | Many languages |
| Guide with clips, and editing | Printed books |
| Attempt comparison, step by step | Scores or grades |
| Voice questions through a private link | Social feed or public profiles |
| Guide history: what changed and who said it | Payments |
| Delete everything | Skills other than cooking |

## Technical approach

See [the tech sheet](tech-sheet.md). Features blocked by outside rules are listed in [the README](../README.md).

## Milestones

Each one must pass before the next begins.

### 0. Prove the loop is useful (no website)

- A command-line script: two videos in; a guide, a list of differences and suggested questions out.
- Test on 3 dishes. For each: the relative's video, the learner's first attempt, the relative's answers, then a second attempt.
- **Pass:**
  - for at least 2 of 3 dishes, the relative says a question brought out something they had not mentioned
  - for at least 2 of 3, the family prefers the second attempt
  - at least half the reported differences are real when checked against the videos
  - no invented amounts or times
- A second attempt often improves through practice alone, so the first test matters most.
- Also record the processing cost per dish and transcription accuracy.

**If comparison fails but the questions work,** let the learner mark the confusing moments themselves and keep the rest of the loop.

### 1. Usable by one family

- Upload, processing status, guide, attempts, voice questions, editing.
- **Pass:** a person who did not build it completes one full loop unaided.

### 2. Shareable

- Accounts, private links, deletion, failed-upload recovery.
- **Pass:** 10 families outside your own circle each complete one loop, and at least 4 film a second attempt.

### 3. Will people pay?

- Offer a paid guide or gift pack, priced above the measured cost.
- **Pass:** at least 3 of those 10 pay, or buy one for someone else.

## Risks

| Risk | Response |
|---|---|
| The app reports false differences | Show both clips; the learner chooses what to send |
| Filming an attempt is too much effort | Accept short clips or photos of key steps |
| The relative gets tired of questions | Two per attempt at most, answered by voice |
| People use it once | Track second attempts; sell per dish or as a gift, not as a subscription |
| Poor transcription of dialects or noisy kitchens | Test this first; allow corrections and typed answers |
| Relatives dislike being filmed | Allow hands-only video and audio-only answers |
| A wrong step causes harm | Show sources, require a family check, start with cooking |
| Private family video leaks | Private by default, expiring links, real deletion |
| The relative has not agreed | Ask for their consent before upload |

## Open decisions

1. Which two languages come first?
2. Which three relatives and dishes will be used for Milestone 0?
3. Is this a business or a portfolio project? A portfolio version can stop after Milestone 2.

## Next step

Film one dish twice on a phone: once by the relative, once by the learner. Use landscape, keep the hands and pan visible, and have each person talk as they work. Then build the Milestone 0 script against that pair.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg">
  <img alt="Pinchlore: family recipes, from the people who make them" src="docs/images/banner-light.svg">
</picture>

Every family has dishes that live in one person's hands. Pinchlore is a private AI helper that collects them: it asks the relative who makes the dish for a video, asks about the parts they forgot to mention, and saves the whole process for the family. When a cook is proud of a dish, they can share it with everyone, and other families can cook it and rate it.

## How a recipe travels

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/how-it-works-dark.svg">
  <img alt="Someone asks for a dish, the relative films it, Pinchlore asks what was left out, the recipe is saved, and everyone can cook it. New questions go back to the relative and their answers join the recipe." src="docs/images/how-it-works-light.svg">
</picture>

## What it looks like

![The website: a 3D pan of dal with spice bowls beside the words "Learn the dish from the person who makes it"](docs/images/website.jpg)

The app fits the screen it's on. On a laptop, the video stays beside the steps:

![Asha's Sunday dal on a laptop, with her video and ingredients beside the steps](frontend/public/site/recipe.jpg)

Recipes that cooks chose to share, with ratings from other families:

![The public recipe feed: dishes from several families with their cooks and star ratings](docs/images/feed.jpg)

On a phone:

| A question about a real difference | The recipe, with the moment in the video | The family's library |
|---|---|---|
| ![A chat asking Asha whether pale onions matter, with her video and Ravi's side by side](docs/images/screen-question.png) | ![Recipe steps, each with a button that opens the video at that second](docs/images/screen-steps.png) | ![Two saved recipes with their pictures](docs/images/screen-library.png) |

The Kapoors and Okafors are invented, and their videos are drawings made for this project.

## What it does for a family

- **Everyone replies in their own time.** Asha can answer on Sunday morning, and Ravi can read it after work in another time zone.
- **It asks what you wouldn't think to ask.** "Cook until ready" becomes "until the oil separates at the edges."
- **Your mistakes become good questions.** Film your own try. If your onions are paler than hers, she sees both clips and says whether it matters.
- **Nobody explains the same dish twice.** Each answer is saved with the recipe, for every cousin who asks later.
- **The recipe outlasts the moment.** The video, the steps and the cook's own words stay together for years.
- **It doesn't make things up.** If nobody said how much salt, the recipe says so.
- **It respects a no.** Relatives can skip a question, answer later or decline. They get one reminder at most.

## Family and Social

Every recipe is one or the other, and starts as **Family**.

| | Family | Social |
|---|---|---|
| Who sees it | Only the family | Anyone, at `/recipes` |
| Who decides | Nobody has to | Only the person who taught it, after seeing exactly what will be public |
| What's in it | Video, steps, questions and answers, history, everyone's tries | A copy of the recipe. The picture and video only if the cook adds them |
| Shown as | The cook's name in the family | A public name the cook chooses |
| Others can | Ask Pip about it and send a try | Rate it, comment, save it for their family, follow the cook, report it |

Later changes in the family don't become public until the cook updates the copy. Making it Family again removes the public copy, its ratings and its video link.

## How it is built

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/architecture-dark.svg">
  <img alt="A Next.js frontend and a FastAPI API behind Caddy, a Postgres database locked by family, Temporal workflows, an agent worker that uses Claude Haiku 5.5, and a media worker for video and speech" src="docs/images/architecture-light.svg">
</picture>

**Each family is sealed off by the database itself.** The API signs in with a role that sees nothing until a family is set, and then sees only that family. The one exception is what a cook chose to share, which is kept as a separate copy. Tests try to break this on every table.

**Waiting is part of the design.** A relative may answer in a minute or in ten days. Temporal keeps each request alive through restarts, reminds once in the relative's daytime, and stops after two weeks. It only ever stores IDs, never what anyone said.

**The AI suggests, and code decides.** Claude understands messages, studies videos and proposes one question at a time. It can't choose who gets messaged or what is shared. Amounts nobody said are marked for the relative to check.

The reasons behind each choice are in the [tech sheet](docs/tech-sheet.md).

## Project structure

```
Pinchlore/
├── frontend/                What people see (Next.js)
│   ├── app/
│   │   ├── (site)/          Public website: home, shared recipes, how it works, sign-in
│   │   ├── app/             The family's space: home, chat, recipes, discover, manage
│   │   └── join/            Opening an invite link
│   ├── components/          Chat, recipes, video, voice, family, sign-in
│   │   ├── social/          The recipe feed, ratings and sharing
│   │   └── site/            The website's moving parts
│   ├── lib/                 Talks to the backend, uploads, notifications, the 3D scene
│   └── e2e/                 Browser tests of the website and the whole journey
│
├── backend/                 Rules, data and the agent (FastAPI, Postgres)
│   ├── app/
│   │   ├── main.py          Families, invites and chat
│   │   ├── accounts.py      Passwords, Google and signing in
│   │   ├── admin.py         What organisers can manage
│   │   ├── social.py        Shared recipes, ratings and follows
│   │   ├── library.py       Reading, correcting and deleting recipes
│   │   ├── uploads.py       Videos that survive a lost connection
│   │   ├── workflows.py     Order, waiting for days, retries
│   │   ├── agent.py         What the agent does, one step at a time
│   │   ├── recordings.py    Prepares videos and voice messages
│   │   ├── brain.py         What the AI is asked, and what it may answer
│   │   ├── openrouter.py    The live AI, its instructions and its budget
│   │   └── …                Database, moderation, notifications, monitoring
│   ├── migrations/          Database changes, in order
│   ├── tests/               Isolation, sign-in, sharing, journeys, media, AI client
│   └── evals/               Checks on the real AI's answers
│
├── infra/                   Web server, Temporal, Grafana and backups
├── docs/                    Tech sheet, deployment guide, plan, pictures
├── scripts/                 Setup, key checks and the demo family
├── prototype/               The first version, kept for reference
│
├── compose.yaml             Starts everything together
└── compose.prod.yaml        Changes for a real server
```

## What works today

| Part | Status |
|---|---|
| Requests, videos, follow-up questions, recipes, tries, corrections, deletion | Tested automatically in a browser, with scripted AI |
| Sharing a recipe, rating, saving, following, reporting and taking it back | Tested automatically, with two families in a browser |
| Sign-in by email or user ID, organiser tools | Tested automatically |
| Continue with Google | Tested against a stand-in for Google. The real one needs [your own Google client](docs/deploy.md#sign-in-with-google) |
| Website and app on phone, tablet and laptop sizes, with and without 3D | Tested automatically in Chrome. Other browsers not checked yet |
| Family isolation, reminders, days of waiting, interrupted uploads | Tested automatically |
| Claude Haiku 5.5: English, Hindi and mixed messages, silent videos, comparing two tries | Passes its checks, on made-up messages and drawn videos. Asking a relative was tried live in the app; a whole live recipe wasn't, because the test credit ran out |
| Speech to text (Whisper) | Built, not tried on real speech yet: OpenRouter needs credit first |
| Notifications | Built, not tried on a real phone yet |
| Monitoring, encrypted backups and restoring them | Tried on one computer |
| Deployment | Files and [guide](docs/deploy.md) ready, no server yet |

It hasn't been used by a real family or with real cooking videos yet.

## Try it

You need Docker running, and Node for the short commands.

```bash
npm run setup
docker compose up --build -d --wait
```

Open http://localhost:4310, start a family and make an invite link. To be two people at once, open the invite in a private window. This is **practice mode**: replies are scripted, free and stay on your computer. To stop, run `docker compose down`; your data is kept.

| To | Run | Also needs |
|---|---|---|
| Fill in two invented families | `npm run demo` | The backend set up with `uv sync` |
| See dashboards, traces and alerts at http://localhost:4320 | `npm run monitor` | About 1 GB of memory |
| See what people reported, and hide or restore it | `npm run moderate` | |
| Run the backend tests | `cd backend && uv run pytest -n 4` | [uv](https://docs.astral.sh/uv/), FFmpeg |
| Run the browser tests | `cd frontend && npm ci && npm run e2e` | Chrome, FFmpeg, the app in practice mode |

### Use the real AI

1. Copy `.env.example` to `.env` and paste your OpenRouter key. The account needs credit: at least $0.50 for speech.
2. Check it with `npm run keys`. This sends one tiny paid request.
3. Set `AI_MODE=live` in `.env` and start the app again.

In testing, one AI call cost between $0.0001 and $0.002, so expect a cent or two for each dish. Each family can spend at most $0.50 a day unless you change `DAILY_BUDGET_USD`. Run `npm run evals` to check the AI's answers yourself.

## Parked for now

These are held back by outside rules. Checked on 2026-12-25.

| Item | The rule | Using instead | To unblock |
|---|---|---|---|
| OpenRouter's free models for real families | [Free requests are limited](https://openrouter.ai/docs/faq) to 50 a day, or 1,000 once you've bought 10 credits, and [some providers may train on what you send](https://openrouter.ai/docs/guides/privacy/provider-logging) | Claude Haiku 5.5, paid, with providers that don't store requests | A free model with the same privacy |
| Extra capacity from several OpenRouter accounts | [The terms](https://openrouter.ai/terms) ban multiple accounts, and [extra keys don't raise limits](https://openrouter.ai/docs/api/reference/limits) | Several keys in one account, one per job | More credits |
| WhatsApp | [Meta limits general-purpose AI assistants](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers) to certain countries, and it is unclear whether a recipe helper counts | Web app notifications | Meta's answer in writing |
| Resetting a password by email, and checking that an email is real | Mail providers need a verified domain | A new link from the organiser, which also lets you choose a new password | A domain and a mail provider |
| Sign-in codes by SMS | Some countries require sender registration | One-time invite links | A launch country and SMS provider |

Before real families use it, three things need checking: OpenRouter's terms for an app used by other people, the privacy law for family videos in each launch country, and the duties that come with hosting public posts there.

**Known limits of the public side:** one person can start several families, so ratings and reports can be gamed until emails are checked. Something three families report is hidden automatically until whoever runs the server looks at it. Comments are words only for now, without photos.

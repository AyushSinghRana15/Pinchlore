<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg">
  <img alt="Pinchlore: family recipes, from the people who make them" src="docs/images/banner-light.svg">
</picture>

Every family has dishes that live in one person's hands. Pinchlore is a private AI helper that collects them: it asks the relative who makes the dish for a video, asks about the parts they forgot to mention, and saves the whole process for the family.

> **Work in progress.** The agent already carries a request between relatives, with scripted replies. Video, AI and the recipe screens are being added. See [what works today](#what-works-today).

## How a recipe travels

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/how-it-works-dark.svg">
  <img alt="Someone asks for a dish, the relative films it, Pinchlore asks what was left out, the recipe is saved, and everyone can cook it. New questions go back to the relative and their answers join the recipe." src="docs/images/how-it-works-light.svg">
</picture>

## What it is designed to do for a family

- **Everyone replies in their own time.** Asha can answer on Sunday morning, and Ravi can read it after work in another time zone.
- **It asks what you wouldn't think to ask.** "Cook until ready" becomes "until the oil separates at the edges."
- **Nobody explains the same dish twice.** Each answer is saved with the recipe, for every cousin who asks later.
- **The recipe outlasts the moment.** The video, the steps and the cook's own words stay together for years.
- **It doesn't make things up.** If nobody said how much salt, the recipe says so.
- **It respects a no.** Relatives can skip a question, answer later or decline. They get one reminder at most.

## How it is built

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/architecture-dark.svg">
  <img alt="Built and tested: Next.js frontend, Caddy, FastAPI API and Postgres database. Planned: Temporal workflows, agent worker, media worker and Claude Haiku 5.5." src="docs/images/architecture-light.svg">
</picture>

**Each family is sealed off by the database itself.** The API signs in with a role that sees nothing until a family is set, and then sees only that family. Tests try to break this on every table.

The reasons behind each choice are in the [tech sheet](docs/tech-sheet.md).

## Project structure

```
Pinchlore/
├── frontend/                What people see (Next.js)
│   ├── app/                 Pages: home, and join by invite link
│   ├── components/          Chat, family list, start a family
│   └── lib/                 Talks to the backend
│
├── backend/                 Rules and data (FastAPI, Postgres)
│   ├── app/
│   │   ├── main.py          Families, invites and chat
│   │   ├── agent.py         What the agent does, one step at a time
│   │   ├── workflows.py     Order, waiting for days, retries
│   │   ├── brain.py         What the AI is asked, and what it may answer
│   │   ├── relay.py         Hands new events to the workflows
│   │   ├── auth.py          Invite links and sign-in sessions
│   │   ├── db.py            Opens the database for one family at a time
│   │   ├── live.py          Tells open screens when something changed
│   │   ├── migrate.py       Creates and updates the database
│   │   └── config.py        Settings and passwords
│   ├── migrations/          Database changes, in order
│   └── tests/               Family isolation, invites, chat
│
├── infra/                   Web server settings
├── docs/                    Plan, tech sheet and the pictures here
├── scripts/                 Setup and API key checks
├── prototype/               First version, being rebuilt above
│
└── compose.yaml             Starts everything together
```

## What works today

| Part | Status |
|---|---|
| Family isolation in Postgres | Built and tested |
| Invites, sign-in, private messages, live updates | Built and tested |
| Web app that works on phones | Built, checked by hand |
| Everything running together in Docker | Built, on one computer |
| Requests, follow-up questions, reminders, waiting for days (Temporal) | Built and tested, with scripted replies |
| Video, speech and AI | In progress |
| Recipe library screens | In progress |
| Deployment and monitoring | Planned |

## Try it

**The app** needs Docker running, and Node for the setup command.

```bash
npm run setup
docker compose up --build -d --wait
```

Open http://localhost:4310, start a family and make an invite link. To be two people at once, open the invite in a private window. Pip, the family's helper, asks the relative, follows up and shares the recipe. For now its replies are scripted. To stop the app, run `docker compose down`; your data is kept.

**The prototype** shows the whole journey, with scripted replies. It needs Node 24 or newer, and FFmpeg.

```bash
cd prototype
npm install
npm run family -- "Singh" "Asha:Grandmother:English" "Ravi:Grandson:English"
npm run demo
```

Open each printed link in its own tab, then ask for "Asha's dal recipe" as Ravi. The video is stored but not studied.

**The backend tests** need Python 3.12, [uv](https://docs.astral.sh/uv/) and Docker running. They start their own temporary Postgres.

```bash
cd backend
uv run pytest
```

**OpenRouter keys** aren't used by any feature yet. To get ready, copy `.env.example` to `.env`, paste your keys there, and check them from the main folder. Checking is free, apart from one tiny paid request with the main key.

```bash
npm run keys
```

## Parked for now

These are held back by outside rules. Checked on 2026-12-25.

| Item | The rule | Using instead | To unblock |
|---|---|---|---|
| OpenRouter's free models for real families | [Free requests are limited](https://openrouter.ai/docs/faq) to 50 a day, or 1,000 once you've bought 10 credits, and [some providers may train on what you send](https://openrouter.ai/docs/guides/privacy/provider-logging) | Claude Haiku 5.5, paid, with providers that don't store requests | A free model with the same privacy |
| Extra capacity from several OpenRouter accounts | [The terms](https://openrouter.ai/terms) ban multiple accounts, and [extra keys don't raise limits](https://openrouter.ai/docs/api/reference/limits) | Several keys in one account, one per job | More credits |
| WhatsApp | [Meta limits general-purpose AI assistants](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers) to certain countries, and it is unclear whether a recipe helper counts | Web app notifications | Meta's answer in writing |
| Sign-in codes by SMS | Some countries require sender registration | One-time invite links | A launch country and SMS provider |

Before real families use it, two things need checking: OpenRouter's terms for an app used by other people, and the privacy law for family videos in each launch country.

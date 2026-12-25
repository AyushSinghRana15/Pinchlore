<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg">
  <img alt="Pinchlore: family recipes, from the people who make them" src="docs/images/banner-light.svg">
</picture>

Every family has dishes that live in one person's hands. Pinchlore is a private AI helper that collects them: it asks the relative who makes the dish for a video, asks about the parts they forgot to mention, and saves the whole process for the family.

> **Work in progress.** The database and API are built and tested. The screens, workflows and AI are next. See [what works today](#what-works-today).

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
  <img alt="Built and tested: FastAPI API and Postgres database. Planned: Next.js web app, Caddy, Temporal workflows, agent worker, media worker and Claude Haiku 5.5." src="docs/images/architecture-light.svg">
</picture>

**Each family is sealed off by the database itself.** The API signs in with a role that sees nothing until a family is set, and then sees only that family. Tests try to break this on every table.

The reasons behind each choice are in the [tech sheet](TECH_SHEET.md).

## Project structure

```
Pinchlore/
├── backend/                 The API and database
│   ├── app/
│   │   ├── main.py          Web addresses: families, invites, chat
│   │   ├── auth.py          Invite links and sign-in sessions
│   │   ├── db.py            Opens the database for one family at a time
│   │   ├── live.py          Tells open screens when something changed
│   │   ├── migrate.py       Creates and updates the database
│   │   └── config.py        Settings and passwords
│   ├── migrations/          Database changes, in order
│   └── tests/
│       ├── test_isolation.py   Tries to reach another family's data
│       └── test_api.py         Invites, chat, sign-out, live updates
│
├── prototype/               First version, with scripted replies
│   ├── src/                 The agent's behaviour, being rebuilt in backend/
│   ├── public/              Its chat and recipe screens
│   └── test/
│
├── scripts/                 Setup and API key checks
├── docs/images/             The pictures on this page
├── PLAN.md                  The idea, milestones and risks
└── TECH_SHEET.md            The stack and the reasons for it
```

## What works today

| Part | Status |
|---|---|
| Family isolation in Postgres | Built and tested |
| Invites, sign-in, private chat, live updates | API built and tested |
| Asking, follow-ups and recipe library | Prototype only, with scripted replies |
| Web app | Next |
| Workflows that wait days (Temporal) | Planned |
| Video, speech and AI | Planned |
| Deployment and monitoring | Planned |

## Try it

**The prototype** shows the whole journey. It needs Node 24 or newer, and FFmpeg.

```bash
cd prototype
npm install
npm run family -- "Singh" "Asha:Grandmother:English" "Ravi:Grandson:English"
npm run demo
```

Open each printed link in its own tab, then ask for "Asha's dal recipe" as Ravi. Replies are scripted, and the video isn't studied.

**The backend tests** need Python 3.12, [uv](https://docs.astral.sh/uv/) and Docker running. They start their own temporary Postgres.

```bash
cd backend
uv run pytest
```

**OpenCode keys** aren't used by any feature yet. To get ready, copy `.env.example` to `.env`, paste your keys there, and check them from the main folder. The check sends one tiny paid request per key.

```bash
npm run keys
```

## Parked for now

These are held back by outside rules. Checked on 2026-12-25.

| Item | The rule | Using instead | To unblock |
|---|---|---|---|
| OpenCode free models | [Free chat models require OpenCode](https://opencode.ai/docs/zen); other apps must use paid ones | Claude Haiku 5.5, paid, through OpenCode | A rule change or written permission |
| Extra capacity from several OpenCode accounts | [The terms](https://opencode.ai/legal/terms-of-service) ban using multiple accounts to get around limits | Several keys in one account, one per job | More credits or a higher limit |
| WhatsApp | [Meta limits general-purpose AI assistants](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing/ai-providers) to certain countries, and it is unclear whether a recipe helper counts | Web app notifications | Meta's answer in writing |
| Sign-in codes by SMS | Some countries require sender registration | One-time invite links | A launch country and SMS provider |

Before real families use it, two things need checking: that OpenCode's terms allow an app like this for other people, and the privacy law for family videos in each launch country.

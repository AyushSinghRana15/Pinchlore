# Tech sheet

Pinchlore. Decided 2026-12-25. Goal: **portfolio project**, so clear architecture, tests, a real deployment and a good demo matter more than scale.

**You** marks your choice. **Default** marks a gap I filled; change any of them before we build.

## Stack

| Layer | Choice | By | Why |
|---|---|---|---|
| Frontend | Next.js, TypeScript, installable web app | You | Relatives open a link; nothing to install |
| API types | TypeScript client generated from FastAPI's OpenAPI schema | Default | Frontend and backend can't drift apart |
| Live updates | Server-sent events | Default | Simpler than WebSockets; messages go up by normal requests |
| Backend | FastAPI, Python 3.12, Pydantic | You | Strong AI and video libraries |
| Database | PostgreSQL with row-level security | You | The database itself blocks access across families |
| Data access | SQLAlchemy, Alembic migrations | Default | Standard and testable |
| Orchestration | Temporal, Python SDK | You | Requests can wait days and survive restarts |
| AI model | Claude Haiku 5.5 through OpenRouter | You | Low cost; reads images; returns structured data |
| Speech to text | Behind one interface; test, then choose | You | Accuracy on your languages is unknown |
| Video | FFmpeg in a separate worker | Default | Heavy work can't slow the API |
| Uploads | Resumable uploads (tus protocol) | Default | Long phone videos survive a lost connection |
| Media storage | Private disk volume behind a storage interface | Default | Enough for one server; can move to S3 later |
| Sign-in | One-time invite link, then a session tied to that device | Default | Replaces phone codes, which are parked |
| Notifications | Web push | Default | Replaces WhatsApp, which is parked |
| Hosting | One rented server, Docker Compose, Caddy for HTTPS | You | Low cost; same setup as local |
| Observability | OpenTelemetry, Grafana, Loki, Tempo, Prometheus | You | Open source; one view across API, workflows and AI |
| CI/CD | GitHub Actions: check, test, build, deploy | Default | Visible proof of quality |

## How it fits together

```
Phone browser
   |  HTTPS
 Caddy --- Next.js
   |
 FastAPI ------ PostgreSQL (row security)
   |                |
 Temporal ----------+   (its own database on the same server)
   |
   +-- agent worker: Haiku 5.5, messages, reminders
   +-- media worker: FFmpeg, speech to text --- private media volume

 All services -> OpenTelemetry -> Prometheus / Loki / Tempo -> Grafana
```

Only Caddy is reachable from the internet. Temporal, Postgres and Grafana are not.

## Who does what

| Part | Responsible for | Must not |
|---|---|---|
| Temporal workflows | Order of steps, waiting, reminders, retries | Call the AI or database directly |
| Activities | One action each: study video, save recipe, send message | Decide what happens next |
| Haiku 5.5 | Understand messages, study pictures, suggest one question | Choose who gets messaged or what is shared |
| FastAPI | Sign-in, permissions, uploads, reading data | Run long work |

**Workflows**

- `RecipeRequest`: ask, wait for video, study, ask up to 5 questions, save, deliver.
- `RelativeInbox`: one per relative, so they only ever have one open request.
- `FollowUp`: send a question the recipe can't answer to the relative, then update the recipe.
- `DeleteRecipe`: remove rows, media and any running workflow.

## Family isolation

1. Every family-owned table has a `family_id` and a forced row-security policy.
2. The API connects as a database role that doesn't own the tables and can't bypass row security.
3. Each transaction sets its family from the signed-in session, never from the request. If it isn't set, no rows are returned.
4. Media paths include the family, and files are served only after a permission check.
5. Temporal keeps a history of its inputs, so workflows carry **IDs only**, never messages or recipe text.
6. Tests try to cross families on every endpoint and table.

An unfinished recipe and its video are visible only to the person teaching it.

## Main tables

`families`, `members`, `invites`, `sessions`, `push_subscriptions`, `messages`, `recipes`, `recipe_versions`, `recipe_steps`, `ingredients`, `recordings`, `transcript_segments`, `questions`, `requests`, `request_askers`, `ai_calls`

Each amount or time links to the transcript or answer it came from. `ai_calls` stores tokens, cost, time and outcome, not the content.

## AI

- **Address:** `https://openrouter.ai/api/v1/chat/completions`, model `anthropic/claude-haiku-5.5`.
- **Privacy:** every request sets `provider.zdr: true`, so OpenRouter only uses providers that don't store it.
- **Free models** can be tried on made-up recipes. Real family data never goes to them.
- **Price:** $0.10 in and $0.50 out per million tokens. Requests over 100,000 tokens cost five times more, so the app keeps each one below that.
- **Estimated cost:** a few US cents per dish. To be measured.
- **Quality risk:** Haiku is the smallest Claude model. A test set of real dishes decides whether it is good enough. The model name is a setting, so upgrading is easy.
- **Output** is checked against a schema. Amounts nobody said are flagged for the family to confirm.
- **We do not train a model.** The app sends requests to an existing one.

### Keys

| Setting | Used for |
|---|---|
| `OPENROUTER_API_KEY` | Chat replies; also used when another line is empty |
| `OPENROUTER_API_KEY_VIDEO` | Studying videos |
| `OPENROUTER_API_KEY_SPEECH` | Speech to text |
| `OPENROUTER_API_KEY_TESTS` | Quality tests |

Separate keys show what each job costs and can be replaced one at a time. The app doesn't switch keys to get past a limit: it waits and retries. More capacity comes from credits and a higher limit on the same account.

### Speech options to test

| Option | Price | Note |
|---|---|---|
| Whisper large v3 turbo, OpenRouter | $0.0002 a minute | Cheapest |
| Whisper large v3, OpenRouter | $0.00045 a minute | May be more accurate |
| faster-whisper on our server | No fee | Private, but slow without a GPU |

Test on at least 5 real recordings per language. Compare wrong words, especially ingredients, amounts and times.

## Privacy

- Relatives agree before their first upload. The screen says who sees the video and which services process it.
- Chats, video stills and speech go only to AI providers with zero data retention. The app names OpenRouter and tells families this.
- Location and other metadata are removed from videos.
- Logs and traces hold IDs and timings, never chats, recipes or keys.
- Deleting a recipe removes its video and history. Backups expire after 30 days.

## Observability

- **Track:** request to finished recipe, waiting time, failed steps, video processing time, AI cost per dish, questions answered or skipped, corrected amounts.
- **Alert on:** API down, workflows stuck, disk over 80%, backup failed, daily AI spend over the limit.
- One trace follows a request from the API through Temporal to the AI call.

## Testing

| Kind | Tool | Covers |
|---|---|---|
| Unit | pytest | Rules and parsing |
| Database | pytest with real Postgres | Family isolation |
| Workflow | Temporal's time-skipping test server | Days of waiting, in seconds |
| Browser | Playwright | Ask, upload, answer, open recipe |
| AI quality | Saved real dishes with expected results | Invented amounts, useful questions |

Normal CI uses a scripted AI, so it is free and repeatable. AI quality tests run on demand.

## Server

Starting estimate: 4 CPU cores, 8 GB memory, 160 GB disk. Measure before renting. Database and media are backed up every night, encrypted, to a different provider. Practise a restore before the demo.

## Known tradeoffs

- One server means an outage stops everything. Fine for a portfolio.
- Temporal and the Grafana stack are heavy for this size. They are here because you chose them and they show real skills.
- iPhone users must add the app to their home screen to get notifications.

## Build order

1. Monorepo, Docker Compose, database, row security and isolation tests
2. Invites, sessions, chat and live updates
3. Temporal workflows with a scripted AI
4. Uploads and video processing
5. Haiku 5.5, speech comparison and AI quality tests
6. Recipe library, versions and follow-up questions
7. Observability, CI/CD, deployment and backups
8. Demo family and walkthrough

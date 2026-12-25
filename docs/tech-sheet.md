# Tech sheet

Pinchlore. Decided 2026-12-25. Goal: **portfolio project**, so clear architecture, tests, a real deployment and a good demo matter more than scale.

**You** marks a choice made by the project owner. **Default** marks a gap filled while building. This describes what is built; the [README](../README.md#what-works-today) says how far each part is tested.

## Stack

| Layer | Choice | By | Why |
|---|---|---|---|
| Frontend | Next.js, TypeScript, installable web app | You | Relatives open a link; nothing to install |
| 3D and motion | three.js for the home page scene, browser view transitions between screens | Default | The scene loads after the page and pauses off screen. A drawing replaces it where 3D can't run, and reduced motion is respected |
| Fonts | Baloo 2 and Mukta, served by the app | Default | Cover Latin and Devanagari; no requests to Google |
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
| Joining | One-time invite link, then a session tied to that device | Default | Replaces phone codes, which are parked. Relatives never need a password |
| Sign-in | Email or user ID with a password (Argon2id), or Google (OpenID Connect with PKCE) | You | Convenient on a second device. Email is the key; the user ID is a second name for it |
| Public recipes | Separate copies in their own tables, with ratings, follows and reports | You | Family tables stay locked, so sharing can only add, never open |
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

- `Conversation`: one per member. Handles their messages in order.
- `RelativeInbox`: one per relative, so they only ever have one open request.
- `Request`: a recipe or a single follow-up question. Ask, wait, remind once, study, ask again or finish.
- `Attempt`: prepare a learner's video and compare it with the relative's.
- `Notify` and `RemoveFiles`: send a notification; delete recordings until they are really gone.

**No lost messages.** A change and its announcement are saved in one database transaction. A relay hands announcements to Temporal and deletes each one only after Temporal has it. The relay's login can read that one table and nothing else. Workflows treat every signal as "look again", so a repeat is harmless.

## Family isolation

1. Every family-owned table has a `family_id` and a forced row-security policy.
2. The API connects as a database role that doesn't own the tables and can't bypass row security.
3. Each transaction sets its family from the signed-in session, never from the request. If it isn't set, no rows are returned.
4. Media paths include the family, and files are served only after a permission check.
5. Temporal keeps a history of its inputs, so workflows carry **IDs only**, never messages or recipe text.
6. Tests try to cross families on every endpoint and table.

An unfinished recipe and its video are visible only to the person teaching it.

**The public side is the one exception, by design.** `cooks`, `posts` and `ratings` can be read by anyone, and written only by the family that owns the row. A post holds a copy of the recipe, so nothing in `recipes` is ever opened. The API never returns the family, member or recipe behind a post. Saves, follows and reports stay private. Three families reporting the same thing hides it, through a database trigger that no family can undo; `npm run moderate` is how the server's operator decides.

## Signing in

- **Sessions** are random tokens in an HttpOnly cookie. The database keeps only their hashes.
- **Passwords** are hashed with Argon2id. A wrong password and an unknown name get the same answer in the same time, and tries are limited by address and by name.
- **Google** is asked only for an email address. Accounts are linked by Google's permanent ID, never by a matching email.
- **A forgotten password** is replaced through a new link from an organiser, because there is no mail provider yet.
- **Organisers** see counts and who has joined, never chats, unfinished recipes or tries. They can't lock or remove each other, and the last one can't step down.

## Main tables

`families`, `members`, `invites`, `sessions`, `logins`, `push_subscriptions`, `messages`, `recipes`, `recipe_versions`, `recordings`, `questions`, `requests`, `request_askers`, `ai_calls`, `outbox`

Public side: `cooks`, `posts`, `ratings`, `follows`, `saves`, `reports`

A recipe's steps and ingredients are saved as one document per version, because they are always read and changed together. Amounts that nobody said or typed are flagged. `ai_calls` stores tokens, cost, time and outcome, not the content.

## AI

- **Address:** `https://openrouter.ai/api/v1/chat/completions`, model `anthropic/claude-haiku-5.5`.
- **Privacy:** every request sets `provider.zdr: true`, so OpenRouter only uses providers that don't store it.
- **Free models** can be tried on made-up recipes. Real family data never goes to them.
- **Price:** $0.10 in and $0.50 out per million tokens. Requests over 100,000 tokens cost five times more, so the app keeps each one below that.
- **Cost:** in testing, one call cost between $0.0001 and $0.002. A dish takes several, so expect a cent or two.
- **Daily limit:** $0.50 for each family by default.
- **Quality risk:** Haiku is the smallest Claude model. It passes the checks in `backend/evals`, which use made-up messages and drawn videos. Real cooking videos still have to show whether it is good enough. The model name is a setting, so upgrading is easy.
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
- Deleting a recipe removes its video and history. Backups are kept for 30 days.

## Observability

- **Track:** finished recipes, questions answered or skipped, failed steps, video processing time, AI cost and speed, API speed.
- **Alert on:** agent stopped, failing steps, API errors, slow API, unusual AI spending. Disk space and failed backups don't have alerts yet.
- One trace follows a request from the API through Temporal to the AI call.

## Testing

| Kind | Tool | Covers |
|---|---|---|
| Unit | pytest | Rules and parsing |
| Database | pytest with real Postgres | Family isolation |
| Workflow | Temporal's time-skipping test server | Days of waiting, in seconds |
| Browser | Playwright | Every website page at three sizes; ask, upload, answer, try, correct, delete, voice message |
| AI quality | `npm run evals`, graded by plain code | Understanding, languages, invented amounts, planted instructions, comparing videos |

Normal CI uses a scripted AI, so it is free and repeatable. AI quality tests run on demand.

## Server

The whole app uses about 800 MB of memory when idle, and about 1 GB more with monitoring. A server with 4 GB is a sensible start. See the [deployment guide](deploy.md). Database and media are backed up every night, encrypted.

## Known tradeoffs

- One server means an outage stops everything. Fine for a portfolio.
- Temporal and the Grafana stack are heavy for this size. They are here because you chose them and they show real skills.
- iPhone users must add the app to their home screen to get notifications.

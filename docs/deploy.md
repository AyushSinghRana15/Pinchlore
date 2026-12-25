# Putting Pinchlore on a server

You need a Linux server with 4 GB of memory and Docker, a domain, and OpenRouter credit. One small server is enough for a handful of families. Everything runs on it, so if it stops, Pinchlore stops.

## First time

1. Point your domain's `A` record at the server. Allow only ports 22, 80 and 443 in its firewall.
2. On the server:

   ```bash
   git clone https://github.com/AyushSinghRana15/Pinchlore.git && cd Pinchlore
   sh scripts/setup.sh
   cp .env.example .env && chmod 600 .env
   chmod 755 infra/secrets && chmod 644 infra/secrets/*   # lets the containers read them; keep other users off this server
   ```

3. Fill in `.env`:

   | Setting | Value |
   |---|---|
   | `DOMAIN` | `pinchlore.example.com` |
   | `PUBLIC_URL` | `https://pinchlore.example.com` |
   | `AI_MODE` | `live` |
   | `OPENROUTER_API_KEY` | Keys made for this server, not the ones from your computer |
   | `COMPOSE_FILE` | `compose.yaml:compose.prod.yaml` |
   | `VERSION` | A released version, such as `v0.2.0` |

4. Start it. Caddy gets the HTTPS certificate by itself.

   ```bash
   docker compose pull --ignore-buildable && docker compose up -d --wait
   ```

   Without released images, use `docker compose up --build -d --wait` instead.

## Sign in with Google

Optional. Without it, the button doesn't appear and everything else works.

1. In [Google Cloud's Clients page](https://console.cloud.google.com/auth/clients), create an OAuth client of type **Web application**.
2. Add this authorised redirect address: `https://pinchlore.example.com/api/google/callback`. For your own computer, use `http://localhost:4310/api/google/callback`.
3. Put its ID and secret in `.env` as `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
4. Run `docker compose up -d --wait`.

While the client is in testing, only the test users you list in Google can sign in with it.

## Looking after public recipes

Anyone can read what cooks share, so someone has to look at reports. Something three families report is hidden until you decide.

| To | Run |
|---|---|
| See what was reported | `npm run moderate` |
| Hide something | `npm run moderate -- hide <id>` |
| Show it again and clear its reports | `npm run moderate -- show <id>` |

## Updating

Back up, change `VERSION`, and start again. The database is upgraded on the way up.

```bash
docker compose exec backup sh /backup.sh now
docker compose pull --ignore-buildable && docker compose up -d --wait
```

To go back, restore the backup into a fresh install of the old version. Older versions can't read a newer database.

## Backups

A backup runs every night and is kept for 30 days. **Copy `infra/secrets/backup_password` somewhere safe now.** Without it, no backup can be opened.

Backups on the same server don't survive losing the server. Send them to S3-compatible storage by adding `RESTIC_REPOSITORY`, `BACKUP_ACCESS_KEY` and `BACKUP_SECRET_KEY` to `.env`.

| To | Run |
|---|---|
| Back up now | `docker compose exec backup sh /backup.sh now` |
| List backups | `docker compose exec backup sh /backup.sh list` |
| Restore into a fresh install | `docker compose exec backup sh /backup.sh restore` |

Restoring refuses to run if the database already has families in it. Requests that were waiting for a relative carry on afterwards. Something a family deleted can stay in backups for up to 30 days.

## Watching it

`npm run monitor` starts Grafana, which listens only on the server itself. Reach it through a tunnel, then open http://localhost:4320:

```bash
ssh -L 4320:localhost:4320 you@your-server
```

It uses about 1 GB of memory. Alerts show there; add a contact point to be told elsewhere.

## Before inviting a real family

- [ ] A test family works on two phones, including a video and a voice message.
- [ ] A backup has been restored somewhere else.
- [ ] The backup password is stored off the server.
- [ ] Someone checks reports regularly, and people know how to reach them.
- [ ] Someone in the family reads the consent text, and it's still accurate.

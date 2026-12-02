# MANICSHIM MUSIC ARCHIVE

This directory contains the read-only Melon MCP discovery and a local personal
archive dashboard. Production infrastructure is unchanged.

## Run the MCP schema audit

Python 3.12+ is sufficient; there are no third-party dependencies.

```bash
python3 scripts/audit_melon_mcp.py --output artifacts/melon-tools.json
python3 -m unittest discover -s tests -v
```

The audit performs only MCP `initialize`, the required initialized notification,
and paginated `tools/list`. It does **not** call a personalized Melon tool. If OAuth
is required before discovery, it exits with the server error instead of requesting
or storing credentials. Use an MCP host's
official browser-based sign-in flow for account authorization; never add cookies,
passwords, or tokens to this repository.

The generated artifact is ignored because live server schemas can change and
must be reviewed at collection time.

## Run the development dashboard

```bash
python3 -m app.server
# open http://127.0.0.1:3400/music/
```

The server prefers the ignored `artifacts/dashboard.live.json` file and falls back
to the isolated `fixtures/dashboard.demo.json`. The UI always labels which mode is
active. PostgreSQL production tables are defined in `migrations/001_initial.sql`.

## Import a connector snapshot

Save the four read-only MCP results (`liked_songs`, `created_playlists`,
`recently_played`, `most_listened_1m`) in a JSON envelope, then run:

```bash
python3 scripts/import_melon_snapshot.py artifacts/melon-raw.json \
  --playlist-tracks artifacts/playlist-tracks-raw.json \
  --extended artifacts/extended-melon-raw.json \
  --artist-details artifacts/artist-details.json
```

The importer accepts the connector's Python-literal result strings, removes owner
identity and unrelated raw fields, deduplicates genres, and never converts recent
items or ranked items into listening events/play counts.

All timestamps are normalized to `Asia/Seoul` and rendered as
`YYYY-MM-DD HH:mm:ss`. Release dates that have date-only precision remain
date-only instead of inventing a time.

## Hourly refresh

`music-archive-refresh.timer` runs hourly with up to five minutes of randomized
delay. It invokes an OAuth-capable host executable configured in
`/etc/music-archive/refresh.env`. The runner rejects stale or incomplete output,
prevents overlapping runs, and atomically preserves the last good dashboard on
failure. The latest attempt is recorded in `artifacts/refresh-status.json`;
failed attempts update only that status and preserve the last good dashboard.
The conversational Melon MCP connection cannot be reused by a host
process; an independently authenticated fetcher is required before enabling the
timer. See `deploy/refresh.env.example` for the output contract.

On the host, complete the one-time browser authorization and enable the timer:

```bash
sudo /home/manic/www/music/deploy/enable-hourly-refresh.sh
```

The OAuth token is stored outside the project at
`/home/manic/.config/manic-music/melon-oauth.json` with mode `0600`.

Melon currently rejects dynamic client registration with HTTP 403. Hourly host
collection therefore publishes a standard Client ID Metadata Document at
`https://music.manic.kr/oauth/client-metadata.json`, with redirect URI
`http://127.0.0.1:8765/callback`. A Melon-issued pre-registered client can still
override it through root-owned `/etc/music-archive/oauth-client.env`, based on
`deploy/oauth-client.env.example`. The OAuth credentials used by a ChatGPT or
Claude connector cannot be exported or reused by this service.

## Host deployment (`music.manic.kr`)

The prepared deployment binds Python only to `127.0.0.1:3400`, keeps it alive
with systemd, and terminates TLS at nginx using the existing certificate path.
Run on the host as root:

```bash
sudo /home/manic/www/music/deploy/install-host.sh
```

The installer refuses to continue unless the certificate is valid for at least
one day and contains either `*.manic.kr` or `music.manic.kr`. Before running it,
create the Cloudflare proxied DNS record `music.manic.kr` pointing to this host
(or add the hostname to the existing named tunnel if that is the active ingress).

## Current boundary

The connected MCP currently exposes no fan/affinity tool and no full listening
event timestamps. Those views therefore remain explicitly unavailable. See
[`docs/session.md`](docs/session.md) for the current completion report.

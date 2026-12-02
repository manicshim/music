#!/usr/bin/env bash
set -euo pipefail

project_dir=/home/manic/www/music
fetcher="$project_dir/scripts/melon_oauth_fetcher.py"

test "$(id -u)" -eq 0 || { echo "run as root" >&2; exit 1; }
install -d -o manic -g manic -m 0700 /home/manic/.config/manic-music
install -d -o root -g manic -m 0750 /etc/music-archive
install -o root -g root -m 0644 "$project_dir/deploy/music-archive-refresh.service" /etc/systemd/system/music-archive-refresh.service
install -o root -g root -m 0644 "$project_dir/deploy/music-archive-refresh.timer" /etc/systemd/system/music-archive-refresh.timer
chmod 0755 "$fetcher"

systemctl restart music-archive.service
metadata_url=https://music.manic.kr/oauth/client-metadata.json
metadata_body="$(curl --fail --silent --show-error --max-time 20 "$metadata_url")"
grep -Fq 'https://music.manic.kr/oauth/client-metadata.json' <<<"$metadata_body" || { echo "OAuth client metadata is not publicly reachable" >&2; exit 1; }

echo "Starting one-time Melon browser authorization as user manic."
if [[ -f /etc/music-archive/oauth-client.env ]]; then
  set -a
  # shellcheck disable=SC1091
  source /etc/music-archive/oauth-client.env
  set +a
fi
test -n "${MELON_OAUTH_CLIENT_ID:-}" || { echo "MELON_OAUTH_CLIENT_ID is required" >&2; exit 1; }
test -n "${MELON_OAUTH_ISSUER:-}" || { echo "MELON_OAUTH_ISSUER is required in /etc/music-archive/oauth-client.env" >&2; exit 1; }
test -n "${MELON_OAUTH_AUTHORIZATION_ENDPOINT:-}" || { echo "MELON_OAUTH_AUTHORIZATION_ENDPOINT is required in /etc/music-archive/oauth-client.env" >&2; exit 1; }
test -n "${MELON_OAUTH_TOKEN_ENDPOINT:-}" || { echo "MELON_OAUTH_TOKEN_ENDPOINT is required in /etc/music-archive/oauth-client.env" >&2; exit 1; }
runuser -u manic --preserve-environment -- "$fetcher" --authorize

printf 'MUSIC_ARCHIVE_OAUTH_FETCHER=%s\n' "$fetcher" > /etc/music-archive/refresh.env
chown root:manic /etc/music-archive/refresh.env
chmod 0640 /etc/music-archive/refresh.env

systemctl daemon-reload
systemctl start music-archive-refresh.service
systemctl enable --now music-archive-refresh.timer
systemctl --no-pager --full status music-archive-refresh.service || true
systemctl list-timers --all music-archive-refresh.timer

#!/usr/bin/env bash
set -euo pipefail

project_dir=/home/manic/www/music
service_source="$project_dir/deploy/music-archive.service"
refresh_service_source="$project_dir/deploy/music-archive-refresh.service"
refresh_timer_source="$project_dir/deploy/music-archive-refresh.timer"
nginx_source="$project_dir/deploy/music.manic.kr.nginx.conf"

test "$(id -u)" -eq 0 || { echo "run as root" >&2; exit 1; }
test -f /etc/letsencrypt/live/manic.kr/fullchain.pem
test -f /etc/letsencrypt/live/manic.kr/privkey.pem
openssl x509 -in /etc/letsencrypt/live/manic.kr/fullchain.pem -noout -checkend 86400
openssl x509 -in /etc/letsencrypt/live/manic.kr/fullchain.pem -noout -text | grep -Eq 'DNS:\*\.manic\.kr|DNS:music\.manic\.kr'

install -o root -g root -m 0644 "$service_source" /etc/systemd/system/music-archive.service
install -o root -g root -m 0644 "$refresh_service_source" /etc/systemd/system/music-archive-refresh.service
install -o root -g root -m 0644 "$refresh_timer_source" /etc/systemd/system/music-archive-refresh.timer
install -o root -g root -m 0644 "$nginx_source" /etc/nginx/conf.d/music.manic.kr.conf
nginx -t
systemctl daemon-reload
systemctl enable --now music-archive.service
if [[ -s /etc/music-archive/refresh.env ]]; then
  fetcher_path="$(sed -n 's/^MUSIC_ARCHIVE_OAUTH_FETCHER=//p' /etc/music-archive/refresh.env | tail -n 1)"
  test -n "$fetcher_path" && test -x "$fetcher_path"
  systemctl enable --now music-archive-refresh.timer
else
  echo "Hourly refresh timer not enabled: configure /etc/music-archive/refresh.env first." >&2
fi
systemctl reload nginx
systemctl --no-pager --full status music-archive.service

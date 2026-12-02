#!/usr/bin/env bash
set -euo pipefail

project_dir=/home/manic/www/music
cookie_file=/home/manic/.config/manic-music/melon-cookies.txt

test "$(id -u)" -eq 0 || { echo "run as root" >&2; exit 1; }
test -f "$cookie_file" || { echo "export www.melon.com cookies in Netscape format to $cookie_file first" >&2; exit 1; }
chown manic:manic "$cookie_file"
chmod 0600 "$cookie_file"
install -o root -g root -m 0644 "$project_dir/deploy/music-archive-fan-refresh.service" /etc/systemd/system/music-archive-fan-refresh.service
install -o root -g root -m 0644 "$project_dir/deploy/music-archive-fan-refresh.timer" /etc/systemd/system/music-archive-fan-refresh.timer
chmod 0755 "$project_dir/scripts/refresh_fan_archive.py"
systemctl daemon-reload
systemctl start music-archive-fan-refresh.service
systemctl enable --now music-archive-fan-refresh.timer
systemctl --no-pager --full status music-archive-fan-refresh.service || true
systemctl list-timers --all music-archive-fan-refresh.timer

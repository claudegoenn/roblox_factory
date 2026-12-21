#!/usr/bin/env bash
# One-time server setup for Ubuntu 22.04/24.04 (run as root on a fresh VPS).
#   1. copy the project to the server:   scp -r roblox_factory root@SERVER_IP:/opt/
#   2. ssh root@SERVER_IP 'bash /opt/roblox_factory/deploy/setup_vps.sh'
set -euo pipefail
APP=/opt/roblox_factory
cd "$APP"

echo "== installing Docker =="
if ! command -v docker >/dev/null; then
  apt-get update -y
  apt-get install -y ca-certificates curl ufw
  curl -fsSL https://get.docker.com | sh
fi

echo "== timezone + firewall =="
timedatectl set-timezone Europe/Berlin || true
ufw allow OpenSSH >/dev/null; ufw allow 8080/tcp >/dev/null; yes | ufw enable >/dev/null || true

echo "== folders + secrets =="
mkdir -p data output models secrets
[ -f .env ] || cp .env.example .env
grep -q '^DASHBOARD_TOKEN=' .env || echo "DASHBOARD_TOKEN=$(head -c 18 /dev/urandom | base64 | tr -dc 'a-zA-Z0-9')" >> .env
chmod 600 .env secrets/* 2>/dev/null || true

echo "== swap (rendering long videos on small servers) =="
if ! swapon --show | grep -q swap; then
  fallocate -l 4G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "== build + start =="
docker compose up -d --build

IP=$(curl -s https://api.ipify.org || hostname -I | awk '{print $1}')
TOKEN=$(grep '^DASHBOARD_TOKEN=' .env | cut -d= -f2)
cat <<EOF

Done. The factory now runs 24/7 and restarts itself after crashes and reboots.
  Dashboard:  http://$IP:8080/?token=$TOKEN
  Logs:       docker logs -f story-factory
  Config:     nano $APP/config.yaml   (picked up on the next cycle, no restart needed)

Still in DRY RUN mode. To go live (README, "Going live"):
  - put your keys in $APP/.env and the YouTube token in $APP/secrets/
  - set publishing.youtube.made_for_kids, then publishing.mode: live and publishing.auto_publish: true
EOF

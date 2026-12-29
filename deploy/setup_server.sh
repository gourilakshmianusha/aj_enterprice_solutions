#!/usr/bin/env bash
# One-shot production setup for the AJES website on a fresh Ubuntu 22.04/24.04 server.
#
#   sudo bash /opt/ajes-website/deploy/setup_server.sh aajes.com you@example.com
#
# Safe to run again: it keeps the existing database, .env and uploads.
# Run it again after DNS points to this server to finish the HTTPS step.
set -euo pipefail

DOMAIN="${1:-}"
EMAIL="${2:-}"
APP_DIR=/opt/ajes-website
DATA_DIR=/var/lib/ajes-website

if [[ -z "$DOMAIN" || -z "$EMAIL" ]]; then
  echo "Usage: sudo bash $0 <domain> <email-for-ssl-notices>   e.g.  sudo bash $0 aajes.com kalpana@visionid.in"
  exit 1
fi
[[ $EUID -eq 0 ]] || { echo "Please run with sudo or as root"; exit 1; }
[[ -f "$APP_DIR/backend/app/main.py" ]] || { echo "Code not found in $APP_DIR – unzip the project there first"; exit 1; }

step() { echo; echo "==> $*"; }

step "1/7 Installing system packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q python3-venv python3-pip postgresql nginx certbot python3-certbot-nginx ufw openssl curl

step "2/7 Firewall (SSH, HTTP, HTTPS only)"
SSH_PORT=$( (sshd -T 2>/dev/null || true) | awk '/^port /{print $2; exit}')
SSH_PORT=${SSH_PORT:-22}
ufw allow "${SSH_PORT}/tcp" >/dev/null          # never lock yourself out of SSH
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
if ufw --force enable >/dev/null 2>&1; then ufw status | head -8; else echo "(firewall could not be enabled here – use your VPS provider's firewall)"; fi

step "3/7 App user and folders"
id ajes &>/dev/null || useradd --system --no-create-home --shell /usr/sbin/nologin ajes
mkdir -p "$DATA_DIR/uploads/products" "$DATA_DIR/uploads/resumes" /var/backups/ajes-website
chown -R ajes:ajes "$DATA_DIR"
chmod 755 "$DATA_DIR" "$DATA_DIR/uploads" "$DATA_DIR/uploads/products"
chmod 700 "$DATA_DIR/uploads/resumes"          # resumes: app only, never nginx
chmod -R a+rX "$APP_DIR"                         # nginx reads the frontend
chmod +x "$APP_DIR/deploy/backup.sh"

step "4/7 PostgreSQL database"
NEW_DB_PASS=""
if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='ajes'" | grep -q 1; then
  NEW_DB_PASS=$(openssl rand -hex 16)
  sudo -u postgres psql -qc "CREATE USER ajes WITH PASSWORD '$NEW_DB_PASS';"
fi
if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='ajes'" | grep -q 1; then
  sudo -u postgres psql -qc "CREATE DATABASE ajes OWNER ajes;"
fi
echo "database ready"

step "5/7 Python environment"
[[ -d "$APP_DIR/venv" ]] || python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install -q --upgrade pip
"$APP_DIR/venv/bin/pip" install -q -r "$APP_DIR/backend/requirements.txt"
chmod -R a+rX "$APP_DIR/venv"

ADMIN_PASS=""
if [[ ! -f "$APP_DIR/.env" ]]; then
  [[ -n "$NEW_DB_PASS" ]] || { echo "DB user exists but .env is missing – set DATABASE_URL manually"; exit 1; }
  ADMIN_PASS=$(openssl rand -base64 18 | tr -d '\n/+=' | cut -c1-20)
  cat > "$APP_DIR/.env" <<EOF
ENVIRONMENT=production
SITE_URL=https://www.${DOMAIN}
DATABASE_URL=postgresql+psycopg://ajes:${NEW_DB_PASS}@localhost:5432/ajes
SECRET_KEY=$(openssl rand -base64 48 | tr -d '\n')
COOKIE_SECURE=true
SESSION_HOURS=8
ADMIN_USERNAME=admin
ADMIN_EMAIL=info@${DOMAIN}
ADMIN_PASSWORD=${ADMIN_PASS}
UPLOAD_DIR=${DATA_DIR}/uploads
SERVE_FRONTEND=false
# E-mail notifications (optional): fill these, then: systemctl restart ajes-website
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=AJ Enterprise Solutions <no-reply@${DOMAIN}>
NOTIFY_EMAIL=${EMAIL}
EOF
fi
chown root:ajes "$APP_DIR/.env"
chmod 640 "$APP_DIR/.env"

step "6/7 App service"
cp "$APP_DIR/deploy/ajes-website.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable ajes-website >/dev/null
systemctl restart ajes-website
for _ in $(seq 1 20); do
  curl -sf http://127.0.0.1:8000/api/health >/dev/null && break
  sleep 1
done
if curl -sf http://127.0.0.1:8000/api/health >/dev/null; then
  echo "app is running"
else
  echo "!! app did not start – last log lines:"; journalctl -u ajes-website -n 40 --no-pager; exit 1
fi

step "7/7 nginx + HTTPS for $DOMAIN"
SERVER_IPS=$(hostname -I; curl -s --max-time 5 https://api.ipify.org || true)
DNS_IP=$(getent ahostsv4 "$DOMAIN" | awk 'NR==1{print $1}')
DNS_WWW=$(getent ahostsv4 "www.$DOMAIN" | awk 'NR==1{print $1}')
echo "server IP(s): $SERVER_IPS"
echo "$DOMAIN -> ${DNS_IP:-not found}    www.$DOMAIN -> ${DNS_WWW:-not found}"

if [[ -n "$DNS_IP" && -n "$DNS_WWW" && " $SERVER_IPS " == *" $DNS_IP "* && " $SERVER_IPS " == *" $DNS_WWW "* ]]; then
  if [[ ! -f "/etc/letsencrypt/live/$DOMAIN/fullchain.pem" ]]; then
    certbot certonly --nginx -d "$DOMAIN" -d "www.$DOMAIN" --agree-tos -m "$EMAIL" --no-eff-email -n
  fi
  if [[ ! -f /etc/letsencrypt/options-ssl-nginx.conf ]]; then   # normally created by certbot
    cat > /etc/letsencrypt/options-ssl-nginx.conf <<'SSL'
ssl_session_cache shared:le_nginx_SSL:10m;
ssl_session_timeout 1440m;
ssl_session_tickets off;
ssl_protocols TLSv1.2 TLSv1.3;
ssl_prefer_server_ciphers off;
SSL
  fi
  sed "s/aajes\.com/$DOMAIN/g" "$APP_DIR/deploy/nginx.conf" > /etc/nginx/sites-available/ajes-website
  ln -sf /etc/nginx/sites-available/ajes-website /etc/nginx/sites-enabled/ajes-website
  rm -f /etc/nginx/sites-enabled/default
  nginx -t && systemctl reload nginx
  HTTPS_DONE=1
else
  echo "!! DNS does not point to this server yet, so HTTPS was skipped."
  echo "   Fix the GoDaddy A/CNAME records, wait a few minutes, then run this script again."
  HTTPS_DONE=0
fi

# nightly backup at 02:15
( crontab -l 2>/dev/null | grep -v ajes-website/deploy/backup.sh; \
  echo "15 2 * * * $APP_DIR/deploy/backup.sh >> /var/log/ajes-backup.log 2>&1" ) | crontab -

echo
echo "==================================================================="
if [[ "$HTTPS_DONE" == 1 ]]; then
  echo " LIVE:   https://www.$DOMAIN"
  echo " ADMIN:  https://www.$DOMAIN/admin/"
else
  echo " App is running, waiting for DNS. Re-run this script once DNS is updated."
fi
if [[ -n "$ADMIN_PASS" ]]; then
  echo
  echo " Admin username: admin"
  echo " Admin password: $ADMIN_PASS"
  echo " >>> Save this now and change it after your first login. <<<"
fi
echo "==================================================================="

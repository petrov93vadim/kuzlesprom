#!/usr/bin/env bash
# Развёртывание сайта kuzlesprom.ru и сервера заявок на чистой ВМ Yandex Compute Cloud
# (Ubuntu 24.04 LTS, зона ru-central1-a). Скрипт можно запускать повторно — он идемпотентен.
# Использование: sudo bash deploy/yc/setup_yc_vm.sh /home/ubuntu/klpx-src
set -euo pipefail

SRC_DIR="${1:-$(pwd)}"

echo "[1/8] Системные пакеты: nginx, python3-venv, certbot, sqlite3"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y nginx python3 python3-venv python3-pip certbot python3-certbot-nginx sqlite3 rsync

echo "[2/8] Системный пользователь klpx и каталоги"
if ! id -u klpx >/dev/null 2>&1; then
  useradd --system --no-create-home --shell /usr/sbin/nologin klpx
fi
install -d -m 755 /opt/klpx /var/www/klpx/dist
install -d -m 750 -o root -g klpx /etc/klpx
install -d -m 700 -o klpx -g klpx /var/lib/klpx

echo "[3/8] Статика сайта dist/"
rsync -a --delete "${SRC_DIR}/dist/" /var/www/klpx/dist/
chown -R www-data:www-data /var/www/klpx/dist

echo "[4/8] Код сервера backend/"
rsync -a --delete --exclude '__pycache__' --exclude '*.pyc' "${SRC_DIR}/backend/" /opt/klpx/backend/
chown -R root:klpx /opt/klpx/backend
chmod -R g+rX,o-rwx /opt/klpx/backend

echo "[5/8] Виртуальное окружение Python"
if [ ! -d /opt/klpx/venv ]; then
  python3 -m venv /opt/klpx/venv
fi
/opt/klpx/venv/bin/pip install --upgrade pip
/opt/klpx/venv/bin/pip install -r /opt/klpx/backend/requirements.txt

echo "[6/8] Настройки /etc/klpx/klpx.env"
if [ ! -f /etc/klpx/klpx.env ]; then
  install -m 640 -o root -g klpx "${SRC_DIR}/backend/.env.example" /etc/klpx/klpx.env
  echo "[ВНИМАНИЕ] Создан /etc/klpx/klpx.env — впишите пароль приложения для info@kuzlesprom.ru (SMTP SSL, порт 465)."
fi

echo "[7/8] Службы systemd: klpx-api и таймер повторной отправки уведомлений"
install -m 644 "${SRC_DIR}/deploy/yc/klpx-api.service" /etc/systemd/system/klpx-api.service
install -m 644 "${SRC_DIR}/deploy/yc/klpx-resend.service" /etc/systemd/system/klpx-resend.service
install -m 644 "${SRC_DIR}/deploy/yc/klpx-resend.timer" /etc/systemd/system/klpx-resend.timer
systemctl daemon-reload
systemctl enable --now klpx-api.service
systemctl restart klpx-api.service
systemctl enable --now klpx-resend.timer

echo "[8/8] Nginx"
install -m 644 "${SRC_DIR}/deploy/yc/nginx-klpx.conf" /etc/nginx/sites-available/klpx.conf
ln -sf /etc/nginx/sites-available/klpx.conf /etc/nginx/sites-enabled/klpx.conf
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx

echo "[OK] Готово. Проверка сервера заявок:"
sleep 2
curl -fsS http://127.0.0.1:8000/api/health
echo
echo "Следующий шаг — сертификат: sudo certbot --nginx -d kuzlesprom.ru -d www.kuzlesprom.ru"

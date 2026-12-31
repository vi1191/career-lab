#!/usr/bin/env bash
# Обновление Career Lab на сервере без полной установки.
#
# Запускать на сервере из /opt/careerlab:
#   sudo bash deploy/update.sh
#
# Чем отличается от install.sh: код уже обновлён через git, поэтому
# rsync папки в саму себя не нужен. Делаются только те шаги, которые
# зависят от новых файлов: права, настройки службы, nginx и перезапуск.
#
# Важно про HTTPS. install.sh и этот скрипт перезаписывают конфиг nginx
# из репозитория, а ssl-блок туда дописывал certbot — без шага 5 сайт
# останется без 443. Поэтому certbot вызывается всегда: если сертификат
# ещё не пора продлевать, он просто заново впишет существующий в конфиг.
set -euo pipefail

DOMAIN="${1:-kariernayalab.ru}"
# Б6: почту не хардкодим. Источник — второй аргумент запуска (deploy.py
# берёт её из KL_OWNER_EMAIL); если не передан, читаем из /etc/careerlab.env,
# где она уже лежит на установленном сервере. Нет ни там, ни там — ошибка.
CERT_EMAIL="${2:-}"
if [ -z "$CERT_EMAIL" ] && [ -f /etc/careerlab.env ]; then
  CERT_EMAIL="$(sed -n 's/^KL_OWNER_EMAIL=//p' /etc/careerlab.env | head -1)"
fi
if [ -z "$CERT_EMAIL" ]; then
  echo "Нужна почта для сертификата: sudo bash deploy/update.sh домен ПочтаВладельца"
  echo "(или задайте KL_OWNER_EMAIL=почта в /etc/careerlab.env)"
  exit 1
fi
APP=/opt/careerlab
DATA=/var/lib/careerlab
SVCUSER=careerlab

cd "$APP"

echo "== 1/6 версия =="
git log --oneline -1
git status --short | head -10 || true

echo "== 2/6 права на файлы =="
chown -R root:root "$APP"
chmod -R a+rX "$APP"

echo "== 3/6 настройки службы =="
if ! grep -q '^KL_OWNER_EMAIL=.' /etc/careerlab.env; then
  if grep -q '^KL_OWNER_EMAIL=' /etc/careerlab.env; then
    sed -i "s|^KL_OWNER_EMAIL=.*|KL_OWNER_EMAIL=$CERT_EMAIL|" /etc/careerlab.env
  else
    echo "KL_OWNER_EMAIL=$CERT_EMAIL" >> /etc/careerlab.env
  fi
  echo "  задан KL_OWNER_EMAIL=$CERT_EMAIL"
else
  echo "  KL_OWNER_EMAIL уже задан"
fi
chmod 600 /etc/careerlab.env
install -m 644 "$APP/deploy/careerlab.service" /etc/systemd/system/careerlab.service
systemctl daemon-reload
systemctl enable careerlab >/dev/null 2>&1 || true
systemctl restart careerlab
sleep 3
echo "  статус: $(systemctl is-active careerlab)"

echo "== 4/6 nginx =="
sed -e "s/example\.ru/$DOMAIN/g" -e "s|__APPDIR__|$APP|g" "$APP/deploy/nginx.conf" \
  > /etc/nginx/sites-available/careerlab
ln -sf /etc/nginx/sites-available/careerlab /etc/nginx/sites-enabled/careerlab
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx

echo "== 5/6 HTTPS =="
# Существующий сертификат просто возвращается в конфиг; новый не выпускается.
certbot --nginx -d "$DOMAIN" -d "www.$DOMAIN" \
  --non-interactive --agree-tos --email "$CERT_EMAIL" --redirect 2>&1 | tail -3

echo "== 6/6 данные и копии =="
chown -R "$SVCUSER":"$SVCUSER" "$DATA"
chmod 750 "$DATA"
if [ -d "$DATA/backups" ]; then
  chmod 750 "$DATA/backups"
  chmod 600 "$DATA/backups"/* 2>/dev/null || true
fi

echo
echo "== проверка =="
sleep 2
curl -s -o /dev/null -w "  http 127.0.0.1:8010 -> %{http_code}\n" http://127.0.0.1:8010/
curl -s -o /dev/null -w "  https $DOMAIN -> %{http_code}\n" "https://$DOMAIN/"
curl -s "https://$DOMAIN/api/auth/me" | head -c 200
echo

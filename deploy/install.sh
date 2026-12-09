#!/usr/bin/env bash
# Установка Career Lab на чистый сервер Ubuntu 24.04.
#
# Запускать из папки проекта, где лежит app.py:
#   sudo bash deploy/install.sh example.ru
#
# Что делает:
#   1. ставит python3, nginx и certbot (если их нет);
#   2. создаёт отдельного пользователя careerlab — приложение не должно
#      работать от root;
#   3. копирует проект в /opt/careerlab;
#   4. заводит папку данных /var/lib/careerlab (там база и копии);
#   5. включает службу careerlab — она сама поднимается после перезагрузки;
#   6. настраивает nginx на домен и включает файрвол;
#   7. выпускает бесплатный сертификат HTTPS.
#
# Повторный запуск безопасен: существующие данные не трогаются.
set -euo pipefail

DOMAIN="${1:-}"
if [ -z "$DOMAIN" ]; then
  echo "Нужен домен: sudo bash deploy/install.sh example.ru"
  exit 1
fi

SRC="$(cd "$(dirname "$0")/.." && pwd)"
APP=/opt/careerlab
DATA=/var/lib/careerlab
USER=careerlab

echo "== 1/7 пакеты =="
export DEBIAN_FRONTEND=noninteractive
# Зеркало Ubuntu иногда отдаёт недокачанный индекс («Mirror sync in progress»).
# На обновлении это не должно валить всю установку: если пакеты уже стоят,
# работаем с тем, что есть, и ставим только недостающее.
apt-get update -qq || echo "  списки пакетов не обновились, беру имеющиеся"
missing=()
for p in python3 nginx certbot python3-certbot-nginx ufw git rsync; do
  dpkg -s "$p" >/dev/null 2>&1 || missing+=("$p")
done
if [ ${#missing[@]} -gt 0 ]; then
  apt-get install -y -qq "${missing[@]}"
fi

# Часовой пояс: статистика «заходы сегодня», дата платежа и графики в консоли
# считаются по локальному времени процесса. На UTC «сегодня» начиналось бы
# в 3 часа ночи по Москве, и сутки в отчёте не совпадали бы с календарём.
if [ "$(timedatectl show -p Timezone --value 2>/dev/null)" != "Europe/Moscow" ]; then
  timedatectl set-timezone Europe/Moscow || true
fi

echo "== 2/7 пользователь $USER =="
if ! id "$USER" >/dev/null 2>&1; then
  # Своя группа: база не должна быть доступна даже на чтение чужим службам.
  useradd --system --user-group --home "$APP" --shell /usr/sbin/nologin "$USER"
fi

echo "== 3/7 файлы приложения =="
mkdir -p "$APP"
# Копируем всё, кроме пользовательских данных и служебного мусора.
rsync -a --delete \
  --exclude '.venv' --exclude '__pycache__' \
  --exclude 'data' --exclude 'data_demo' --exclude 'data_server' \
  --exclude '.git' --exclude 'tools/shots' \
  "$SRC"/ "$APP"/
# Звёздный каталог — не пользовательские данные, а часть программы:
# вкладка «Космос» читает его из папки проекта.
mkdir -p "$APP/data"
for f in sky_stars.json sky_lines.json; do
  if [ -f "$SRC/data/$f" ]; then
    cp "$SRC/data/$f" "$APP/data/$f"
  fi
done
chown -R root:root "$APP"
chmod -R a+rX "$APP"

echo "== 4/7 данные в $DATA =="
mkdir -p "$DATA"
# База и копии доступны только самому приложению: ни nginx, ни другие
# службы их не читают.
chown -R "$USER":"$USER" "$DATA"
chmod 750 "$DATA"

echo "== 5/7 служба =="
install -m 644 "$APP/deploy/careerlab.service" /etc/systemd/system/careerlab.service
systemctl daemon-reload
systemctl enable careerlab
systemctl restart careerlab

echo "== 6/7 nginx и файрвол =="
sed "s/example\.ru/$DOMAIN/g" "$APP/deploy/nginx.conf" \
  > /etc/nginx/sites-available/careerlab
ln -sf /etc/nginx/sites-available/careerlab /etc/nginx/sites-enabled/careerlab
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx

ufw allow OpenSSH >/dev/null
ufw allow 'Nginx Full' >/dev/null
ufw --force enable >/dev/null

echo "== 7/7 HTTPS =="
# Если DNS ещё не указывает на этот сервер, certbot не сможет проверить
# домен. Это не повод валить установку: сайт уже работает по http.
if certbot --nginx -d "$DOMAIN" -d "www.$DOMAIN" \
     --non-interactive --agree-tos --register-unsafely-without-email \
     --redirect; then
  echo "HTTPS включён."
else
  echo "Сертификат пока не выпущен — обычно потому, что домен ещё не"
  echo "указывает на этот сервер. Повторите позже:"
  echo "  sudo certbot --nginx -d $DOMAIN -d www.$DOMAIN"
fi

echo
echo "Готово. Проверка:"
echo "  curl -s http://127.0.0.1:8010/api/auth/me"
echo "  systemctl status careerlab"
echo "  journalctl -u careerlab -n 30"
echo
echo "Пароль от консоли владельца напечатан при первом запуске:"
echo "  journalctl -u careerlab | grep 'пароль от консоли'"

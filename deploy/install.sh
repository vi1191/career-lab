#!/usr/bin/env bash
# Установка Career Lab на чистый сервер Ubuntu 24.04.
#
# Запускать из папки проекта, где лежит app.py:
#   sudo bash deploy/install.sh example.ru [почта_для_сертификата]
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
CERTBOT_EMAIL="${2:-}"
if [ -z "$DOMAIN" ]; then
  echo "Нужен домен: sudo bash deploy/install.sh example.ru [почта]"
  exit 1
fi

SRC="$(cd "$(dirname "$0")/.." && pwd)"
APP=/opt/careerlab
DATA=/var/lib/careerlab
USER=careerlab

echo "== 1/8 пакеты =="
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

echo "== 2/8 пользователь $USER =="
if ! id "$USER" >/dev/null 2>&1; then
  # Своя группа: база не должна быть доступна даже на чтение чужим службам.
  useradd --system --user-group --home "$APP" --shell /usr/sbin/nologin "$USER"
fi

echo "== 3/8 файлы приложения =="
mkdir -p "$APP"
# Копируем всё, кроме пользовательских данных и служебного мусора.
rsync -a --delete \
  --exclude '.venv' --exclude '__pycache__' \
  --exclude 'data' --exclude 'data_demo' --exclude 'data_server' \
  --exclude '.git' --exclude 'tools/shots' \
  "$SRC"/ "$APP"/
# Статичные справочники — не пользовательские данные, а часть программы:
# «Космос» читает звёздный каталог, справочник городов — data/cities.json.
mkdir -p "$APP/data"
for f in sky_stars.json sky_lines.json cities.json; do
  if [ -f "$SRC/data/$f" ]; then
    cp "$SRC/data/$f" "$APP/data/$f"
  fi
done
chown -R root:root "$APP"
chmod -R a+rX "$APP"

echo "== 4/8 данные в $DATA =="
mkdir -p "$DATA"
# База и копии доступны только самому приложению: ни nginx, ни другие
# службы их не читают.
chown -R "$USER":"$USER" "$DATA"
chmod 750 "$DATA"

echo "== 5/8 служба =="
# Настройки, которых нет в репозитории: пароль почты и ключи оплаты.
# Файл создаётся один раз и при обновлении не трогается — иначе каждый
# выпуск новой версии стирал бы доступ к почте и платежам.
if [ ! -f /etc/careerlab.env ]; then
  cat > /etc/careerlab.env <<'ENVEOF'
# Секреты сервиса. Права 600, читает только служба careerlab.
# Почта: письма о сбросе пароля и подтверждении родителя.
# KL_SMTP_HOST=smtp.beget.com
# KL_SMTP_PORT=465
# KL_SMTP_USER=info@kariernayalab.ru
# KL_SMTP_PASS=
# Оплата ЮKassa.
# KL_YOOKASSA_SHOP_ID=
# KL_YOOKASSA_SECRET=
# Кабинет провайдера сервера в консоли владельца: тариф, цена, баланс, диск.
# KL_BEGET_LOGIN=
# KL_BEGET_PASS=
# Почта владельца: этот аккаунт получает роль owner и доступ к консоли
# независимо от того, кто зарегистрировался первым. Если аккаунта с этой
# почтой ещё нет — зарегистрируйтесь на сайте под ней, роль придёт сама.
# Б6: не хардкодим — берём из аргумента запуска, иначе впишите вручную.
KL_OWNER_EMAIL=${CERTBOT_EMAIL:-}
ENVEOF
  echo "  создан /etc/careerlab.env — впишите туда пароль почты и ключи оплаты"
fi
chmod 600 /etc/careerlab.env
# Почта владельца должна быть задана: без неё owner становится первый
# зарегистрированный. Заполняем из аргумента запуска; если почты нет —
# просим вписать вручную (Б6: в репозитории её не держим).
if ! grep -q '^KL_OWNER_EMAIL=.' /etc/careerlab.env; then
  if [ -n "${CERTBOT_EMAIL:-}" ]; then
    # Строка может быть и пустой («KL_OWNER_EMAIL=»): тогда заменяем, а не
    # добавляем вторую — иначе действует первая и новая игнорируется.
    if grep -q '^KL_OWNER_EMAIL=' /etc/careerlab.env; then
      sed -i "s|^KL_OWNER_EMAIL=.*|KL_OWNER_EMAIL=${CERTBOT_EMAIL}|" /etc/careerlab.env
    else
      echo "KL_OWNER_EMAIL=${CERTBOT_EMAIL}" >> /etc/careerlab.env
    fi
    echo "  в /etc/careerlab.env задан KL_OWNER_EMAIL=${CERTBOT_EMAIL}"
  else
    echo "  ВНИМАНИЕ: впишите KL_OWNER_EMAIL=ваша_почта в /etc/careerlab.env"
    echo "  (без неё владельцем станет первый зарегистрированный аккаунт)"
  fi
fi
install -m 644 "$APP/deploy/careerlab.service" /etc/systemd/system/careerlab.service
systemctl daemon-reload
systemctl enable careerlab
systemctl restart careerlab

echo "== 6/8 nginx и файрвол =="
# В конфиге два подставляемых значения: домен и папка приложения. Второе
# нужно, чтобы nginx искал статику там же, куда легло приложение.
sed -e "s/example\.ru/$DOMAIN/g" -e "s|__APPDIR__|$APP|g" "$APP/deploy/nginx.conf" \
  > /etc/nginx/sites-available/careerlab
ln -sf /etc/nginx/sites-available/careerlab /etc/nginx/sites-enabled/careerlab
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx

ufw allow OpenSSH >/dev/null
ufw allow 'Nginx Full' >/dev/null
ufw --force enable >/dev/null

echo "== 7/8 HTTPS =="
# Если DNS ещё не указывает на этот сервер, certbot не сможет проверить
# домен. Это не повод валить установку: сайт уже работает по http.
# Почта нужна, чтобы Let's Encrypt предупредил об истечении сертификата:
# без неё сайт молча упадёт в «небезопасное соединение» через 90 дней.
if [ -n "$CERTBOT_EMAIL" ]; then
  CERTBOT_ARGS=(--email "$CERTBOT_EMAIL")
else
  CERTBOT_ARGS=(--register-unsafely-without-email)
  echo "  почта не указана — об истечении сертификата никто не уведомит."
  echo "  Повторите с почтой: sudo certbot --nginx -d $DOMAIN -d www.$DOMAIN -m ваша@почта.ru"
fi
if certbot --nginx -d "$DOMAIN" -d "www.$DOMAIN" \
     --non-interactive --agree-tos "${CERTBOT_ARGS[@]}" \
     --redirect; then
  echo "HTTPS включён."
else
  echo "Сертификат пока не выпущен — обычно потому, что домен ещё не"
  echo "указывает на этот сервер. Повторите позже:"
  echo "  sudo certbot --nginx -d $DOMAIN -d www.$DOMAIN"
fi

echo "== 8/8 доступ на сервер =="
# Публичный сервер сканируют непрерывно: подбор по паролю идёт сутками.
# Ключ SSH надёжнее пароля, поэтому вход по паролю отключаем — НО только
# когда ключ уже добавлен, иначе эта же команда закроет вам вход.
if [ -s /root/.ssh/authorized_keys ]; then
  mkdir -p /etc/ssh/sshd_config.d
  cat > /etc/ssh/sshd_config.d/99-careerlab.conf <<'SSHCONF'
# Включено install.sh Career Lab. Вход только по ключу.
# Вернуть пароль: удалить этот файл и systemctl restart ssh.
PermitRootLogin prohibit-password
PasswordAuthentication no
KbdInteractiveAuthentication no
MaxAuthTries 4
LoginGraceTime 30
SSHCONF
  # Проверка конфигурации до перезапуска: с битым sshd легко остаться
  # без доступа к серверу.
  if sshd -t; then
    systemctl reload ssh 2>/dev/null || systemctl reload sshd
    echo "SSH: вход по паролю отключён, только ключ."
  else
    rm -f /etc/ssh/sshd_config.d/99-careerlab.conf
    echo "Конфигурация sshd после правки не прошла проверку — откатились."
  fi
else
  echo "Ключей в /root/.ssh/authorized_keys нет — SSH не трогаем."
  echo "Иначе отключение пароля осталось бы без запасного входа."
fi

# Блокировка повторных неудачных входов по всей системе.
if command -v fail2ban-client >/dev/null 2>&1 || apt-get install -y -qq fail2ban; then
  cat > /etc/fail2ban/jail.d/careerlab.conf <<'F2B'
[sshd]
enabled = true
port = 22
maxretry = 5
findtime = 10m
bantime = 2h
backend = systemd
F2B
  systemctl enable fail2ban >/dev/null 2>&1
  systemctl restart fail2ban 2>/dev/null \
    && echo "fail2ban: 5 неудачных входов за 10 минут — бан на 2 часа." \
    || echo "fail2ban установлен, но не запустился — проверьте journalctl -u fail2ban."
fi

# Копии базы лежат рядом с самой базой и содержат анкеты людей.
if [ -d "$DATA/backups" ]; then
  chmod 750 "$DATA/backups"
  chmod 600 "$DATA/backups"/* 2>/dev/null || true
fi

echo
echo "Готово. Проверка:"
echo "  curl -s http://127.0.0.1:8010/api/auth/me"
echo "  systemctl status careerlab"
echo "  journalctl -u careerlab -n 30"
echo
echo "Пароль от консоли владельца напечатан при первом запуске:"
echo "  journalctl -u careerlab | grep 'пароль от консоли'"

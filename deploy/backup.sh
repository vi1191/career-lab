#!/usr/bin/env bash
# Ежедневная резервная копия для сервера (cron).
#
# Приложение уже делает копию само раз в сутки, пока работает. Этот
# скрипт нужен на случай, когда служба лежит: cron сработает всё равно.
#
# Установка (один раз):
#   sudo cp deploy/backup.sh /usr/local/bin/careerlab-backup
#   sudo chmod +x /usr/local/bin/careerlab-backup
#   sudo crontab -e
#   # в конец файла:
#   30 4 * * * /usr/local/bin/careerlab-backup >> /var/log/careerlab-backup.log 2>&1
#
# Копии складываются в /var/lib/careerlab/backups и чистятся сами.
set -euo pipefail

cd /opt/careerlab
# Копию делает тот же пользователь, что и приложение: иначе файлы в
# /var/lib/careerlab окажутся принадлежащими root, и приложение не сможет
# удалять старые копии при ротации.
exec sudo -u careerlab env KL_DATA_DIR=/var/lib/careerlab \
  /usr/bin/python3 -m core.backup

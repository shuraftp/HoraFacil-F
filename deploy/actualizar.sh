#!/usr/bin/env bash
# Actualiza HoraFácil en el servidor EC2 tras un `git pull`.
# Uso (en el servidor):  bash deploy/actualizar.sh
set -euo pipefail
cd "$(dirname "$0")/.."

git pull
.venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py collectstatic --noinput
.venv/bin/python manage.py check --deploy || true
sudo systemctl restart horafacil
echo "HoraFácil actualizado."

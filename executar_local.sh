#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
set -a
source "${LAB_ENV_FILE:-./.env}"
set +a

: "${FIREBASE_PROJECT_ID:?Informe FIREBASE_PROJECT_ID no perfil}"
: "${FIREBASE_API_KEY:?Informe FIREBASE_API_KEY no perfil}"
: "${FIREBASE_AUTH_DOMAIN:?Informe FIREBASE_AUTH_DOMAIN no perfil}"
: "${FIREBASE_APP_ID:?Informe FIREBASE_APP_ID no perfil}"
: "${FIREBASE_ALLOWED_EMAIL:?Informe FIREBASE_ALLOWED_EMAIL no perfil}"

if [[ -n "${PYTHON_EXECUTABLE:-}" ]]; then
  python_executable="$PYTHON_EXECUTABLE"
elif [[ -n "${VIRTUAL_ENV:-}" && -x "$VIRTUAL_ENV/bin/python" ]]; then
  python_executable="$VIRTUAL_ENV/bin/python"
elif [[ -x .venv/bin/python ]]; then
  python_executable=".venv/bin/python"
else
  python_executable="$(command -v python3)"
fi

exec "$python_executable" main.py

#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
set -a
source "${LAB_ENV_FILE:-./.env}"
set +a
if [[ "${VERIFICAR_ANTES_DEPLOY:-false}" == true ]]; then
  bash verificar_ambiente.sh
fi

: "${GCP_PROJECT_ID:?Informe GCP_PROJECT_ID no perfil}"
: "${GCP_REGION:?Informe GCP_REGION no perfil}"
: "${DATAFLOW_SUBSCRIPTION:?Informe DATAFLOW_SUBSCRIPTION no perfil}"
: "${DATAFLOW_BUCKET:?Informe DATAFLOW_BUCKET no perfil}"
: "${BQ_DATASET:?Informe BQ_DATASET no perfil}"
: "${CLOUD_SQL_CONNECTION_NAME:?Informe CLOUD_SQL_CONNECTION_NAME no perfil}"
: "${POSTGRES_DB:?Informe POSTGRES_DB no perfil}"
: "${POSTGRES_USER:?Informe POSTGRES_USER no perfil}"
: "${POSTGRES_PASSWORD_SECRET:?Informe POSTGRES_PASSWORD_SECRET no perfil}"
schema_postgres="${POSTGRES_SCHEMA:-streaming_lab}"
workers="${DATAFLOW_NUM_WORKERS:-1}"
workers_max="${DATAFLOW_MAX_WORKERS:-1}"
ip_postgres="${POSTGRES_IP_TYPE:-PUBLIC}"
if [[ ! "$workers" =~ ^[1-9][0-9]*$ || ! "$workers_max" =~ ^[1-9][0-9]*$ ]] || (( workers > workers_max )); then
  printf 'Quantidade de workers invalida.\n' >&2
  exit 1
fi
if [[ "$ip_postgres" != PUBLIC && "$ip_postgres" != PRIVATE ]]; then
  printf 'POSTGRES_IP_TYPE deve ser PUBLIC ou PRIVATE.\n' >&2
  exit 1
fi
if [[ ! "$schema_postgres" =~ ^[a-z_][a-z0-9_]{0,62}$ ]]; then
  printf 'POSTGRES_SCHEMA invalido.\n' >&2
  exit 1
fi

nome_job="transacoes-demo-$(date -u +%Y%m%d-%H%M%S)"

if [[ -n "${PYTHON_EXECUTABLE:-}" ]]; then
  python_executable="$PYTHON_EXECUTABLE"
elif [[ -n "${VIRTUAL_ENV:-}" && -x "$VIRTUAL_ENV/bin/python" ]]; then
  python_executable="$VIRTUAL_ENV/bin/python"
elif [[ -x .runtime/venv-beam/bin/python ]]; then
  python_executable=".runtime/venv-beam/bin/python"
else
  python_executable="$(command -v python3)"
fi

if ! "$python_executable" -c 'import apache_beam' >/dev/null 2>&1; then
  printf 'Apache Beam nao esta instalado no Python selecionado. Configure PYTHON_EXECUTABLE ou instale requirements-beam.txt.\n' >&2
  exit 1
fi

"$python_executable" pipeline.py \
  --runner=DataflowRunner --streaming \
  --job_name="$nome_job" --no_wait_until_finish \
  --project="$GCP_PROJECT_ID" --region="$GCP_REGION" \
  --temp_location="gs://$DATAFLOW_BUCKET/temp" \
  --staging_location="gs://$DATAFLOW_BUCKET/staging" \
  --num_workers="$workers" --max_num_workers="$workers_max" \
  --service_account_email="${DATAFLOW_SERVICE_ACCOUNT:-transacoes-dataflow@${GCP_PROJECT_ID}.iam.gserviceaccount.com}" \
  --requirements_file=requirements-beam.txt --setup_file=./setup.py \
  --assinatura="projects/$GCP_PROJECT_ID/subscriptions/$DATAFLOW_SUBSCRIPTION" \
  --dataset="$GCP_PROJECT_ID:$BQ_DATASET" \
  --instancia="$CLOUD_SQL_CONNECTION_NAME" --banco="$POSTGRES_DB" \
  --schema-postgres="$schema_postgres" \
  --ip-postgres="$ip_postgres" \
  --usuario="$POSTGRES_USER" \
  --segredo="projects/$GCP_PROJECT_ID/secrets/$POSTGRES_PASSWORD_SECRET/versions/latest"

printf '\nJob submetido: %s\n' "$nome_job"
printf 'Acompanhe o estado no Dataflow antes de publicar ou encerrar.\n'

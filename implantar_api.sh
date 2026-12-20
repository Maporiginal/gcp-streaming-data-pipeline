#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
set -a
source "${LAB_ENV_FILE:-./.env}"
set +a
if [[ "${VERIFICAR_ANTES_DEPLOY:-false}" == true ]]; then
  bash verificar_ambiente.sh
fi

: "${GCP_PROJECT_ID:?Informe GCP_PROJECT_ID no .env}"
: "${GCP_REGION:?Informe GCP_REGION no .env}"
: "${PUBSUB_TOPIC:?Informe PUBSUB_TOPIC no .env}"
: "${FIREBASE_PROJECT_ID:?Informe FIREBASE_PROJECT_ID no .env}"
: "${FIREBASE_ALLOWED_EMAIL:?Informe FIREBASE_ALLOWED_EMAIL no .env}"
: "${FRONTEND_ORIGIN:?Informe FRONTEND_ORIGIN no .env}"

servico_api="${CLOUD_RUN_SERVICE:-transacoes-api}"
api_gateway="${GATEWAY_API:-transacoes-demo}"
gateway="${GATEWAY_NAME:-transacoes-demo}"
regiao_gateway="${GATEWAY_REGION:-$GCP_REGION}"
conta_api="${CLOUD_RUN_SERVICE_ACCOUNT:-transacoes-api@${GCP_PROJECT_ID}.iam.gserviceaccount.com}"
conta_gateway="${GATEWAY_SERVICE_ACCOUNT:-transacoes-gateway@${GCP_PROJECT_ID}.iam.gserviceaccount.com}"
configuracao="transacoes-$(date -u +%Y%m%d%H%M%S)"
diretorio_temporario="$(mktemp -d)"
arquivo_openapi="$diretorio_temporario/openapi.yaml"
trap 'rm -f "$arquivo_openapi"; rmdir "$diretorio_temporario"' EXIT

for valor in "$GCP_PROJECT_ID" "$PUBSUB_TOPIC" "$FIREBASE_PROJECT_ID" "$FIREBASE_ALLOWED_EMAIL" "$FRONTEND_ORIGIN"; do
  if [[ "$valor" == *'|'* || "$valor" == *$'\n'* ]]; then
    printf 'Configuracao invalida: caractere reservado ou quebra de linha.\n' >&2
    exit 1
  fi
done

command -v python3 >/dev/null || { printf 'Python 3 nao encontrado.\n' >&2; exit 1; }

gcloud run deploy "$servico_api" --project="$GCP_PROJECT_ID" --region="$GCP_REGION" \
  --source=. --service-account="$conta_api" --no-allow-unauthenticated \
  --set-env-vars="^|^GCP_PROJECT_ID=$GCP_PROJECT_ID|PUBSUB_TOPIC=$PUBSUB_TOPIC|FIREBASE_PROJECT_ID=$FIREBASE_PROJECT_ID|FIREBASE_ALLOWED_EMAIL=$FIREBASE_ALLOWED_EMAIL|FRONTEND_ORIGIN=$FRONTEND_ORIGIN|BEHIND_GATEWAY=true" --quiet

CLOUD_RUN_URL="$(gcloud run services describe "$servico_api" --project="$GCP_PROJECT_ID" --region="$GCP_REGION" --format='value(status.url)')"
export CLOUD_RUN_URL FIREBASE_PROJECT_ID
python3 -c 'import os, pathlib, sys; modelo = pathlib.Path("gateway.openapi.yaml").read_text(); modelo = modelo.replace("${CLOUD_RUN_URL}", os.environ["CLOUD_RUN_URL"]); modelo = modelo.replace("${FIREBASE_PROJECT_ID}", os.environ["FIREBASE_PROJECT_ID"]); pathlib.Path(sys.argv[1]).write_text(modelo)' "$arquivo_openapi"

gcloud run services add-iam-policy-binding "$servico_api" --project="$GCP_PROJECT_ID" --region="$GCP_REGION" \
  --member="serviceAccount:$conta_gateway" --role=roles/run.invoker --quiet
gcloud api-gateway api-configs create "$configuracao" --project="$GCP_PROJECT_ID" --api="$api_gateway" \
  --openapi-spec="$arquivo_openapi" --backend-auth-service-account="$conta_gateway" --quiet
gcloud api-gateway gateways update "$gateway" --project="$GCP_PROJECT_ID" --location="$regiao_gateway" \
  --api="$api_gateway" --api-config="$configuracao" --quiet

printf '\nImplantacao concluida. Atualize GATEWAY_URL no .env com o hostname do gateway:\n'
gcloud api-gateway gateways describe "$gateway" --project="$GCP_PROJECT_ID" --location="$regiao_gateway" --format='value(defaultHostname)'

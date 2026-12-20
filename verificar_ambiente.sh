#!/usr/bin/env bash
set -uo pipefail
cd -- "$(dirname -- "$0")"
perfil="${LAB_ENV_FILE:-./.env}"
if [[ ! -f "$perfil" ]]; then
  printf 'AUSENTE: arquivo de configuracao\n' >&2
  exit 1
fi
set -a
source "$perfil"
set +a
falhas=0
for nome in GCP_PROJECT_ID GCP_REGION PUBSUB_TOPIC DATAFLOW_SUBSCRIPTION DATAFLOW_BUCKET BQ_DATASET CLOUD_SQL_CONNECTION_NAME POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD_SECRET FIREBASE_PROJECT_ID FIREBASE_API_KEY FIREBASE_AUTH_DOMAIN FIREBASE_APP_ID FIREBASE_ALLOWED_EMAIL; do
  if [[ -z "${!nome:-}" ]]; then
    printf 'AUSENTE: %s\n' "$nome"
    falhas=1
  else
    printf 'OK: %s configurado\n' "$nome"
  fi
done
if (( falhas )); then exit 1; fi
verificar() {
  local nome="$1" saida status
  shift
  saida="$("$@" 2>&1)"
  status=$?
  if (( status == 0 )) && [[ "$nome" == 'identidade CLI' && -z "$saida" ]]; then
    printf 'AUSENTE: %s\n' "$nome"
    falhas=1
  elif (( status == 0 )); then
    printf 'OK: %s\n' "$nome"
  elif [[ "$saida" == *PERMISSION_DENIED* || "$saida" == *'Permission denied'* || "$saida" == *'403'* ]]; then
    printf 'SEM ACESSO: %s\n' "$nome"
    falhas=1
  elif [[ "$saida" == *NOT_FOUND* || "$saida" == *'not found'* || "$saida" == *'404'* ]]; then
    printf 'AUSENTE: %s\n' "$nome"
    falhas=1
  else
    printf 'NAO VERIFICADO: %s\n' "$nome"
    falhas=1
  fi
}
verificar 'identidade CLI' gcloud auth list --filter=status:ACTIVE --format=value\(account\)
verificar 'credenciais ADC' gcloud auth application-default print-access-token
verificar 'projeto' gcloud projects describe "$GCP_PROJECT_ID" --format=value\(projectId\)
verificar 'topico' gcloud pubsub topics describe "$PUBSUB_TOPIC" --project="$GCP_PROJECT_ID"
verificar 'assinatura' gcloud pubsub subscriptions describe "$DATAFLOW_SUBSCRIPTION" --project="$GCP_PROJECT_ID"
verificar 'bucket' gcloud storage buckets describe "gs://$DATAFLOW_BUCKET" --project="$GCP_PROJECT_ID"
verificar 'dataset' bq --project_id="$GCP_PROJECT_ID" show --format=none "$BQ_DATASET"
instancia="${CLOUD_SQL_CONNECTION_NAME##*:}"
verificar 'instancia Cloud SQL' gcloud sql instances describe "$instancia" --project="$GCP_PROJECT_ID"
verificar 'referencia do secret' gcloud secrets describe "$POSTGRES_PASSWORD_SECRET" --project="$GCP_PROJECT_ID"
for conta in "${CLOUD_RUN_SERVICE_ACCOUNT:-transacoes-api@${GCP_PROJECT_ID}.iam.gserviceaccount.com}" "${GATEWAY_SERVICE_ACCOUNT:-transacoes-gateway@${GCP_PROJECT_ID}.iam.gserviceaccount.com}" "${DATAFLOW_SERVICE_ACCOUNT:-transacoes-dataflow@${GCP_PROJECT_ID}.iam.gserviceaccount.com}"; do
  verificar 'conta de servico' gcloud iam service-accounts describe "$conta" --project="$GCP_PROJECT_ID"
done
printf 'NAO VERIFICADO: permissoes efetivas dos workers e conectividade privada\n'
exit "$falhas"

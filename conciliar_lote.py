import argparse
import os
import re
from decimal import Decimal
from uuid import UUID

from google.cloud import bigquery, secretmanager
from google.cloud.sql.connector import Connector, IPTypes


def main() -> int:
    argumentos = argparse.ArgumentParser()
    argumentos.add_argument("job_id", type=UUID)
    argumentos.add_argument("quantidade", type=int)
    lote = argumentos.parse_args()
    if lote.quantidade < 1:
        argumentos.error("quantidade deve ser positiva")

    segredo = os.getenv("POSTGRES_READER_PASSWORD_SECRET", "")
    usuario = os.getenv("POSTGRES_READER_USER", "")
    if segredo == "" or usuario == "":
        argumentos.error(
            "Configure POSTGRES_READER_USER e POSTGRES_READER_PASSWORD_SECRET "
            "com uma identidade de leitura no PostgreSQL."
        )

    projeto = os.environ["GCP_PROJECT_ID"]
    dataset = os.environ["BQ_DATASET"]
    schema = os.getenv("POSTGRES_SCHEMA", "streaming_lab")
    tipo_ip = os.getenv("POSTGRES_IP_TYPE", "PUBLIC")
    if tipo_ip not in ("PUBLIC", "PRIVATE"):
        argumentos.error("POSTGRES_IP_TYPE deve ser PUBLIC ou PRIVATE")
    if re.fullmatch(r"[a-z0-9][a-z0-9-]*", projeto) is None:
        argumentos.error("GCP_PROJECT_ID invalido")
    if re.fullmatch(r"[A-Za-z0-9_]+", dataset) is None:
        argumentos.error("BQ_DATASET invalido")
    if re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", schema) is None:
        argumentos.error("POSTGRES_SCHEMA invalido")

    job_id = str(lote.job_id)
    parametros = bigquery.QueryJobConfig(query_parameters=[
        bigquery.ScalarQueryParameter("job_id", "STRING", job_id),
    ])
    cliente_bigquery = bigquery.Client(project=projeto)
    registros_bigquery = cliente_bigquery.query(
        f"""SELECT transaction_id, cliente, valor, regiao, status
            FROM `{projeto}.{dataset}.transacoes`
            WHERE job_id = @job_id""",
        job_config=parametros,
    ).result()
    transacoes_bigquery = normalizar_transacoes(registros_bigquery)

    cliente_segredos = secretmanager.SecretManagerServiceClient()
    senha = cliente_segredos.access_secret_version(
        name=f"projects/{projeto}/secrets/{segredo}/versions/latest",
    ).payload.data.decode("utf-8")
    with Connector(refresh_strategy="LAZY") as conector:
        conexao = conector.connect(
            os.environ["CLOUD_SQL_CONNECTION_NAME"], "pg8000",
            user=usuario, password=senha, db=os.environ["POSTGRES_DB"], ip_type=IPTypes[tipo_ip],
        )
        try:
            cursor = conexao.cursor()
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(
                f"""SELECT transaction_id, cliente, valor, regiao, status
                    FROM "{schema}".transacoes
                    WHERE job_id = CAST(%s AS uuid)""",
                (job_id,),
            )
            transacoes_postgres = normalizar_transacoes(cursor.fetchall())
        finally:
            conexao.close()

    ids_bigquery = transacoes_bigquery.keys()
    ids_postgres = transacoes_postgres.keys()
    divergencias = sum(
        transacoes_bigquery[id_transacao] != transacoes_postgres[id_transacao]
        for id_transacao in ids_bigquery & ids_postgres
    )
    print(f"BigQuery: {len(ids_bigquery)}; PostgreSQL: {len(ids_postgres)}")
    print(f"Somente BigQuery: {len(ids_bigquery - ids_postgres)}; somente PostgreSQL: {len(ids_postgres - ids_bigquery)}")
    print(f"Transacoes com campos divergentes: {divergencias}")
    if len(ids_bigquery) == lote.quantidade and transacoes_bigquery == transacoes_postgres:
        return 0
    return 1


def normalizar_transacoes(registros) -> dict:
    transacoes = {}
    for id_transacao, cliente, valor, regiao, status in registros:
        id_transacao = str(UUID(str(id_transacao)))
        if id_transacao in transacoes:
            raise ValueError("Destino retornou transaction_id duplicado")
        transacoes[id_transacao] = (cliente, Decimal(str(valor)), regiao, status)
    return transacoes


if __name__ == "__main__":
    raise SystemExit(main())

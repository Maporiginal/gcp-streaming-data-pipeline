import logging
import re
from decimal import Decimal

import apache_beam as beam
from apache_beam.options.pipeline_options import PipelineOptions, SetupOptions
from google.cloud import secretmanager
from google.cloud.sql.connector import Connector, IPTypes

from validacao import validar_transacao


class Configuracao(PipelineOptions):
    @classmethod
    def _add_argparse_args(cls, parser):
        for nome in ("assinatura", "dataset", "instancia", "banco", "usuario", "segredo"):
            parser.add_argument(f"--{nome}", required=True)
        parser.add_argument("--schema-postgres", default="streaming_lab")
        parser.add_argument("--ip-postgres", choices=("PUBLIC", "PRIVATE"), default="PUBLIC")


def main():
    opcoes = PipelineOptions()
    opcoes.view_as(SetupOptions).save_main_session = True
    config = opcoes.view_as(Configuracao)
    gravador_postgres = GravarPostgres(
        config.instancia, config.banco, config.usuario, config.segredo, config.schema_postgres, config.ip_postgres,
    )
    with beam.Pipeline(options=opcoes) as pipeline:
        transacoes = (
            pipeline
            | "Ler Pub/Sub" >> beam.io.ReadFromPubSub(subscription=config.assinatura)
            | "Validar" >> beam.ParDo(Validar()).with_outputs("rejeicoes", main="validas")
        )
        transacoes.rejeicoes | "Gravar rejeicoes" >> beam.io.WriteToBigQuery(
            f"{config.dataset}.rejeicoes", schema="mensagem:STRING,motivo:STRING",
            method=beam.io.WriteToBigQuery.Method.STORAGE_WRITE_API,
        )
        resultado_bigquery = transacoes.validas | "Gravar BigQuery" >> beam.io.WriteToBigQuery(
            f"{config.dataset}.transacoes_staging",
            schema="transaction_id:STRING,job_id:STRING,cliente:STRING,regiao:STRING,status:STRING,valor:NUMERIC",
            method=beam.io.WriteToBigQuery.Method.STREAMING_INSERTS,
        )
        resultado_bigquery.failed_rows_with_errors | "Registrar falhas BigQuery" >> beam.Map(registrar_falha_bigquery)
        transacoes.validas | "Gravar PostgreSQL" >> beam.ParDo(
            gravador_postgres
        )


def registrar_falha_bigquery(falha):
    destino, transacao, erros = falha
    logging.error("Falha BigQuery: destino=%s transaction_id=%s erros=%s", destino, transacao.get("transaction_id"), erros)
    raise RuntimeError("Falha de gravacao no BigQuery; verifique os logs do Dataflow")


class Validar(beam.DoFn):
    def process(self, mensagem):
        try:
            yield validar_transacao(mensagem)
        except (ValueError, UnicodeError) as falha:
            yield beam.pvalue.TaggedOutput("rejeicoes", {
                "mensagem": mensagem.decode("utf-8", errors="replace"),
                "motivo": str(falha),
            })


class GravarPostgres(beam.DoFn):
    def __init__(self, instancia, banco, usuario, segredo, schema, tipo_ip="PUBLIC"):
        if re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", schema) is None:
            raise ValueError("Schema PostgreSQL invalido")
        self.instancia = instancia
        self.banco = banco
        self.usuario = usuario
        self.segredo = segredo
        self.schema = schema
        if tipo_ip not in ("PUBLIC", "PRIVATE"):
            raise ValueError("Tipo de IP PostgreSQL invalido")
        self.tipo_ip = tipo_ip

    def setup(self):
        cliente = secretmanager.SecretManagerServiceClient()
        self.senha = cliente.access_secret_version(name=self.segredo).payload.data.decode("utf-8")
        self.conector = Connector(refresh_strategy="LAZY")

    def process(self, transacao):
        try:
            conexao = self.conector.connect(
                self.instancia, "pg8000", user=self.usuario,
                password=self.senha, db=self.banco, ip_type=IPTypes[self.tipo_ip],
            )
            try:
                cursor = conexao.cursor()
                cursor.execute(
                    f"""INSERT INTO "{self.schema}".transacoes
                       (transaction_id, job_id, cliente, valor, regiao, status)
                       VALUES (%s, %s, %s, %s, %s, %s)
                       ON CONFLICT (transaction_id) DO NOTHING""",
                    (transacao["transaction_id"], transacao["job_id"], transacao["cliente"],
                     Decimal(transacao["valor"]), transacao["regiao"], transacao["status"]),
                )
                conexao.commit()
            finally:
                conexao.close()
            return []
        except Exception:
            logging.error("Falha PostgreSQL: transaction_id=%s", transacao["transaction_id"])
            raise

    def teardown(self):
        self.conector.close()


if __name__ == "__main__":
    main()

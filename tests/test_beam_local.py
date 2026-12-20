import importlib.util
import json
import unittest


@unittest.skipUnless(importlib.util.find_spec("apache_beam"), "Requer requirements-beam.txt")
class BeamLocalTests(unittest.TestCase):
    def test_separa_transacoes_validas_de_rejeicoes_tecnicas(self):
        import apache_beam as beam
        from apache_beam.options.pipeline_options import PipelineOptions
        from apache_beam.runners.portability.fn_api_runner import FnApiRunner
        from apache_beam.testing.test_pipeline import TestPipeline
        from apache_beam.testing.util import assert_that, equal_to

        from pipeline import Validar

        transacao = {
            "transaction_id": "00000000-0000-4000-8000-000000000001",
            "job_id": "00000000-0000-4000-8000-000000000002",
            "cliente": "Cliente sintético",
            "regiao": "MG",
            "status": "REJECTED",
            "valor": "15.20",
        }
        opcoes = PipelineOptions([
            "--project=projeto-ficticio", "--no_auth",
            "--assinatura=ficticia", "--dataset=ficticio",
            "--instancia=ficticia", "--banco=ficticio", "--usuario=ficticio", "--segredo=ficticio",
        ])
        with TestPipeline(runner=FnApiRunner(), options=opcoes) as pipeline:
            saidas = (
                pipeline
                | beam.Create([json.dumps(transacao).encode("utf-8"), b"{}", b"\xff"])
                | beam.ParDo(Validar()).with_outputs("rejeicoes", main="validas")
            )
            assert_that(saidas.validas, equal_to([transacao]), label="Verificar validas")
            mensagens = saidas.rejeicoes | beam.Map(lambda rejeicao: rejeicao["mensagem"])
            assert_that(mensagens, equal_to(["{}", "�"]), label="Verificar rejeicoes")

    def test_gravacao_postgres_e_idempotente_e_nao_emite_saida(self):
        from decimal import Decimal

        from pipeline import GravarPostgres

        class CursorSimulado:
            def __init__(self):
                self.sql = ""
                self.parametros = ()

            def execute(self, sql, parametros):
                self.sql = sql
                self.parametros = parametros

        class ConexaoSimulada:
            def __init__(self):
                self.cursor_simulado = CursorSimulado()
                self.confirmou = False
                self.fechou = False

            def cursor(self):
                return self.cursor_simulado

            def commit(self):
                self.confirmou = True

            def close(self):
                self.fechou = True

        class ConectorSimulado:
            def __init__(self, conexao):
                self.conexao = conexao

            def connect(self, *argumentos, **opcoes):
                return self.conexao

        transacao = {
            "transaction_id": "00000000-0000-4000-8000-000000000001",
            "job_id": "00000000-0000-4000-8000-000000000002",
            "cliente": "Cliente sintético",
            "valor": "15.20",
            "regiao": "MG",
            "status": "APPROVED",
        }
        conexao = ConexaoSimulada()
        gravador = GravarPostgres(
            "instancia-ficticia", "banco-ficticio", "usuario-ficticio",
            "segredo-ficticio", "schema_ficticio",
        )
        gravador.conector = ConectorSimulado(conexao)
        gravador.senha = "senha-sintetica"

        resultado = gravador.process(transacao)

        self.assertEqual([], resultado)
        self.assertIn("ON CONFLICT (transaction_id) DO NOTHING", conexao.cursor_simulado.sql)
        self.assertEqual(Decimal("15.20"), conexao.cursor_simulado.parametros[3])
        self.assertTrue(conexao.confirmou)
        self.assertTrue(conexao.fechou)

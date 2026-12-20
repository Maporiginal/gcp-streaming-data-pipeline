import json
import unittest
from unittest.mock import patch

import main as api


def main() -> None:
    unittest.main()


class FutureSimulado:
    def __init__(self, id_mensagem_pubsub: str, falha: Exception | None = None):
        self.id_mensagem_pubsub = id_mensagem_pubsub
        self.falha = falha

    def result(self) -> str:
        if self.falha is not None:
            raise self.falha
        return self.id_mensagem_pubsub


class PublicadorSimulado:
    def __init__(self):
        self.chamadas_publicacao = []
        self.encerrado = False

    def topic_path(self, project_id: str, topic_id: str) -> str:
        return f"projects/{project_id}/topics/{topic_id}"

    def publish(self, caminho_topico: str, mensagem: bytes, **atributos_pubsub: str) -> FutureSimulado:
        self.chamadas_publicacao.append((caminho_topico, mensagem, atributos_pubsub))
        return FutureSimulado(f"message-{len(self.chamadas_publicacao)}")

    def stop(self) -> None:
        self.encerrado = True


class PubSubPublicationTests(unittest.TestCase):
    def test_rota_confirma_publicacao_simulada(self):
        publicador = PublicadorSimulado()
        with patch.object(api.pubsub_v1, "PublisherClient", return_value=publicador):
            resposta = api.criar_job(
                api.JobRequest(quantity=50),
                usuario={"email": "operador@example.invalid"},
            )

        self.assertEqual(resposta["mensagens_geradas"], 50)
        self.assertEqual(resposta["mensagens_publicadas"], 50)
        self.assertEqual(len(publicador.chamadas_publicacao), 50)

    def test_publica_50_mensagens_individuais_com_atributos(self):
        publicador = PublicadorSimulado()
        transacoes = []
        numero = 0

        while numero < 50:
            numero = numero + 1
            transacoes.append(
                {
                    "transaction_id": f"tx-{numero}",
                    "job_id": "job-123",
                    "cliente": "Joao",
                }
            )

        with patch.multiple(api, PUBSUB_PROJECT_ID="projeto-ficticio", PUBSUB_TOPIC_ID="topico-ficticio"), patch.object(api.pubsub_v1, "PublisherClient", return_value=publicador):
            resultado = api.publicar_transacoes(transacoes, "job-123")

        self.assertEqual(len(publicador.chamadas_publicacao), 50)
        self.assertEqual(resultado["mensagens_publicadas"], 50)
        self.assertEqual(resultado["falhas_publicacao"], [])
        self.assertTrue(publicador.encerrado)

        caminho_topico, corpo_mensagem, atributos_pubsub = publicador.chamadas_publicacao[0]
        self.assertEqual(
            caminho_topico,
            "projects/projeto-ficticio/topics/topico-ficticio",
        )
        self.assertEqual(json.loads(corpo_mensagem.decode("utf-8")), transacoes[0])
        self.assertEqual(atributos_pubsub["job_id"], "job-123")
        self.assertEqual(atributos_pubsub["transaction_id"], "tx-1")

    def test_contabiliza_falha_parcial_sem_repetir_publicacoes(self):
        publicador = PublicadorSimulado()
        futuros_publicacao = [
            FutureSimulado("message-1"),
            FutureSimulado("", falha=RuntimeError("falha simulada")),
        ]

        def publicar_simulado(caminho_topico: str, mensagem: bytes, **atributos_pubsub: str) -> FutureSimulado:
            publicador.chamadas_publicacao.append((caminho_topico, mensagem, atributos_pubsub))
            indice_publicacao = len(publicador.chamadas_publicacao) - 1
            return futuros_publicacao[indice_publicacao]

        publicador.publish = publicar_simulado
        transacoes = [
            {"transaction_id": "tx-1", "job_id": "job-123"},
            {"transaction_id": "tx-2", "job_id": "job-123"},
        ]

        with patch.object(api.pubsub_v1, "PublisherClient", return_value=publicador):
            resultado = api.publicar_transacoes(transacoes, "job-123")

        self.assertEqual(len(publicador.chamadas_publicacao), 2)
        self.assertEqual(resultado["mensagens_publicadas"], 1)
        self.assertEqual(resultado["falhas_publicacao"], ["RuntimeError"])
        self.assertTrue(publicador.encerrado)


if __name__ == "__main__":
    main()

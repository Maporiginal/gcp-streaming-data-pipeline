import json
import unittest
import uuid

from validacao import validar_transacao


class ValidacaoTest(unittest.TestCase):
    def test_status_rejected_e_transacao_valida(self):
        evento = dict(transaction_id=str(uuid.uuid4()), job_id=str(uuid.uuid4()),
                      cliente="Ana", valor="15.20", regiao="MG", status="REJECTED")
        self.assertEqual(validar_transacao(json.dumps(evento).encode()), evento)
        for valor in ("NaN", "0", "1.001"):
            evento["valor"] = valor
            with self.subTest(valor=valor), self.assertRaises(ValueError):
                validar_transacao(json.dumps(evento).encode())

    def test_json_invalido(self):
        with self.assertRaises(ValueError):
            validar_transacao(b"{")

import os
import subprocess
import sys
import unittest
from pathlib import Path


class ConciliacaoConfigTests(unittest.TestCase):
    def test_conciliacao_informa_configuracao_de_leitura_ausente_sem_acessar_gcp(self):
        raiz_projeto = Path.cwd()
        ambiente = {
            "PATH": os.environ["PATH"],
            "GCP_PROJECT_ID": "projeto-ficticio",
            "BQ_DATASET": "dataset_ficticio",
        }
        resposta = subprocess.run(
            [
                sys.executable,
                str(raiz_projeto / "conciliar_lote.py"),
                "00000000-0000-4000-8000-000000000002",
                "50",
            ],
            cwd=raiz_projeto,
            env=ambiente,
            capture_output=True,
            text=True,
        )

        self.assertEqual(2, resposta.returncode)
        self.assertIn("POSTGRES_READER_USER", resposta.stderr)
        self.assertIn("POSTGRES_READER_PASSWORD_SECRET", resposta.stderr)
        self.assertNotIn("Traceback", resposta.stderr)

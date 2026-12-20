import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class PerfilDataflowTests(unittest.TestCase):
    def test_perfis_alternativos_parametrizam_submissao_sem_acessar_gcp(self):
        with TemporaryDirectory() as temporario:
            pasta = Path(temporario)
            simulador = pasta / "python"
            simulador.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\"\n")
            simulador.chmod(0o700)
            for nome, regiao in (("alfa", "us-east1"), ("beta", "europe-west1")):
                with self.subTest(perfil=nome):
                    perfil = pasta / f"{nome}.env"
                    valores = {
                        "GCP_PROJECT_ID": f"projeto-{nome}",
                        "GCP_REGION": regiao,
                        "DATAFLOW_SUBSCRIPTION": f"assinatura-{nome}",
                        "DATAFLOW_BUCKET": f"bucket-{nome}",
                        "BQ_DATASET": f"dataset_{nome}",
                        "CLOUD_SQL_CONNECTION_NAME": f"projeto-{nome}:{regiao}:instancia-{nome}",
                        "POSTGRES_DB": f"banco_{nome}",
                        "POSTGRES_SCHEMA": f"schema_{nome}",
                        "POSTGRES_USER": f"worker_{nome}",
                        "POSTGRES_PASSWORD_SECRET": f"secret-{nome}",
                        "DATAFLOW_SERVICE_ACCOUNT": f"worker-{nome}@example.invalid",
                        "DATAFLOW_NUM_WORKERS": "2",
                        "DATAFLOW_MAX_WORKERS": "3",
                        "POSTGRES_IP_TYPE": "PRIVATE",
                    }
                    perfil.write_text("".join(f"{chave}={valor}\n" for chave, valor in valores.items()))
                    resposta = subprocess.run(
                        ["bash", "executar_dataflow.sh"],
                        env={
                            "PATH": f"{pasta}:{os.defpath}",
                            "LAB_ENV_FILE": str(perfil),
                            "PYTHON_EXECUTABLE": str(simulador),
                        },
                        capture_output=True, text=True, check=True,
                    )
                    self.assertIn(f"--project=projeto-{nome}", resposta.stdout)
                    self.assertIn(f"--region={regiao}", resposta.stdout)
                    self.assertIn(f"--assinatura=projects/projeto-{nome}/subscriptions/assinatura-{nome}", resposta.stdout)
                    self.assertIn(f"--dataset=projeto-{nome}:dataset_{nome}", resposta.stdout)
                    self.assertIn(f"--instancia={valores['CLOUD_SQL_CONNECTION_NAME']}", resposta.stdout)
                    self.assertIn(f"--schema-postgres=schema_{nome}", resposta.stdout)
                    self.assertIn("--num_workers=2", resposta.stdout)
                    self.assertIn("--max_num_workers=3", resposta.stdout)
                    self.assertIn("--ip-postgres=PRIVATE", resposta.stdout)
                    self.assertIn(f"--service_account_email={valores['DATAFLOW_SERVICE_ACCOUNT']}", resposta.stdout)
                    with perfil.open("a") as arquivo_perfil:
                        arquivo_perfil.write("POSTGRES_SCHEMA='schema.invalido'\n")
                    resposta_invalida = subprocess.run(
                        ["bash", "executar_dataflow.sh"],
                        env={
                            "PATH": f"{pasta}:{os.defpath}",
                            "LAB_ENV_FILE": str(perfil),
                            "PYTHON_EXECUTABLE": str(simulador),
                        },
                        capture_output=True, text=True, check=False,
                    )
                    self.assertEqual(resposta_invalida.returncode, 1)
                    self.assertIn("POSTGRES_SCHEMA invalido", resposta_invalida.stderr)
                    self.assertEqual(resposta_invalida.stdout, "")

    def test_workers_invalidos_bloqueiam_submissao(self):
        with TemporaryDirectory() as temporario:
            perfil = Path(temporario) / "perfil.env"
            perfil.write_text("GCP_PROJECT_ID=p\nGCP_REGION=r\nDATAFLOW_SUBSCRIPTION=s\nDATAFLOW_BUCKET=b\nBQ_DATASET=d\nCLOUD_SQL_CONNECTION_NAME=p:r:i\nPOSTGRES_DB=b\nPOSTGRES_USER=u\nPOSTGRES_PASSWORD_SECRET=s\nDATAFLOW_NUM_WORKERS=2\nDATAFLOW_MAX_WORKERS=1\n")
            resposta = subprocess.run(["bash", "executar_dataflow.sh"], env={"PATH": os.defpath, "LAB_ENV_FILE": str(perfil)}, capture_output=True, text=True)
            self.assertNotEqual(resposta.returncode, 0)
            self.assertIn("workers invalida", resposta.stderr)

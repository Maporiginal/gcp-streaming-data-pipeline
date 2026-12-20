import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class PerfilApiTests(unittest.TestCase):
    def test_perfis_isolam_deploy_api_e_gateway(self):
        with TemporaryDirectory() as temporario:
            pasta = Path(temporario)
            simulador = pasta / "gcloud"
            simulador.write_text(
                "#!/bin/sh\n"
                "printf '%s\\n' \"$*\" >> \"$REGISTRO_COMANDOS\"\n"
                'if [ "$1 $2 $3" = "run services describe" ]; then\n'
                '  printf "https://api-%s.example.invalid\\n" "$GCP_PROJECT_ID"\n'
                "fi\n"
                'for argumento in "$@"; do\n'
                '  case "$argumento" in --openapi-spec=*) cp "${argumento#*=}" "$REGISTRO_OPENAPI";; esac\n'
                "done\n"
            )
            simulador.chmod(0o700)
            for nome, regiao_api, regiao_gateway in (
                ("alfa", "us-east1", "us-central1"),
                ("beta", "europe-west1", "europe-west2"),
            ):
                with self.subTest(perfil=nome):
                    perfil = pasta / f"{nome}.env"
                    comandos = pasta / f"{nome}.comandos"
                    openapi = pasta / f"{nome}.openapi"
                    valores = {
                        "GCP_PROJECT_ID": f"projeto-{nome}",
                        "GCP_REGION": regiao_api,
                        "GATEWAY_REGION": regiao_gateway,
                        "PUBSUB_TOPIC": f"topico-{nome}",
                        "FIREBASE_PROJECT_ID": f"firebase-{nome}",
                        "FIREBASE_ALLOWED_EMAIL": f"{nome}@example.invalid",
                        "FRONTEND_ORIGIN": "http://localhost:8001",
                        "CLOUD_RUN_SERVICE_ACCOUNT": f"api-{nome}@example.invalid",
                        "GATEWAY_SERVICE_ACCOUNT": f"gateway-{nome}@example.invalid",
                    }
                    perfil.write_text("".join(f"{chave}={valor}\n" for chave, valor in valores.items()))
                    subprocess.run(
                        ["bash", "implantar_api.sh"],
                        env={
                            "PATH": f"{pasta}:{os.defpath}",
                            "LAB_ENV_FILE": str(perfil),
                            "REGISTRO_COMANDOS": str(comandos),
                            "REGISTRO_OPENAPI": str(openapi),
                        },
                        capture_output=True, text=True, check=True,
                    )
                    execucoes = comandos.read_text().splitlines()
                    self.assertTrue(all(f"--project=projeto-{nome}" in linha for linha in execucoes))
                    self.assertIn(f"--region={regiao_api}", execucoes[0])
                    self.assertIn(f"--service-account=api-{nome}@example.invalid", execucoes[0])
                    self.assertIn(f"PUBSUB_TOPIC=topico-{nome}", execucoes[0])
                    self.assertIn("--no-allow-unauthenticated", execucoes[0])
                    self.assertIn(f"--backend-auth-service-account=gateway-{nome}@example.invalid", execucoes[3])
                    self.assertIn(f"--location={regiao_gateway}", execucoes[4])
                    especificacao = openapi.read_text()
                    self.assertIn(f"x-google-audiences: firebase-{nome}", especificacao)
                    self.assertIn(f"address: https://api-projeto-{nome}.example.invalid", especificacao)
                    self.assertNotIn("${", especificacao)

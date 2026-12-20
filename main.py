import json
import os
import random
import uuid
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.cloud import pubsub_v1
from google.oauth2 import id_token
from pydantic import BaseModel


app = FastAPI()
BASE_DIR = Path(".")
FIREBASE_PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "")
FIREBASE_ID_TOKEN_CERTIFICATES_URL = "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com"
EMAIL_AUTORIZADO = os.getenv("FIREBASE_ALLOWED_EMAIL", "")
PUBSUB_PROJECT_ID = os.getenv("GCP_PROJECT_ID", "")
PUBSUB_TOPIC_ID = os.getenv("PUBSUB_TOPIC", "")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:8001")],
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
autenticacao = HTTPBearer(auto_error=False)


class JobRequest(BaseModel):
    quantity: int


def main() -> None:
    host_local = os.getenv("LOCAL_HOST", "127.0.0.1")
    porta_local = int(os.getenv("LOCAL_PORT", "8001"))
    uvicorn.run(app, host=host_local, port=porta_local)


def publicar_transacoes(
    transacoes: list[dict[str, str]],
    job_id: str,
) -> dict[str, object]:
    publicador = pubsub_v1.PublisherClient()
    caminho_topico = publicador.topic_path(PUBSUB_PROJECT_ID, PUBSUB_TOPIC_ID)
    futuros_publicacao = []
    falhas_publicacao = []
    ids_mensagens_pubsub = []

    try:
        for transacao in transacoes:
            mensagem: bytes = json.dumps(
                transacao,
                ensure_ascii=False,
            ).encode("utf-8")

            try:
                publicacao_pendente = publicador.publish(
                    caminho_topico,
                    mensagem,
                    job_id=job_id,
                    transaction_id=transacao["transaction_id"],
                )
                futuros_publicacao.append(publicacao_pendente)
            except Exception as falha:
                falhas_publicacao.append(type(falha).__name__)

        for publicacao_pendente in futuros_publicacao:
            try:
                id_mensagem_pubsub = publicacao_pendente.result()
                ids_mensagens_pubsub.append(id_mensagem_pubsub)
            except Exception as falha:
                falhas_publicacao.append(type(falha).__name__)
    finally:
        publicador.stop()

    return {
        "topico": caminho_topico,
        "mensagens_publicadas": len(ids_mensagens_pubsub),
        "mensagem_ids": ids_mensagens_pubsub,
        "falhas_publicacao": falhas_publicacao,
    }


def verificar_usuario(
    credenciais: HTTPAuthorizationCredentials | None = Depends(autenticacao),
    token_encaminhado: str | None = Header(default=None, alias="X-Forwarded-Authorization"),
) -> dict:
    if os.getenv("BEHIND_GATEWAY") == "true":
        if isinstance(token_encaminhado, str) is False or token_encaminhado.startswith("Bearer ") is False:
            raise HTTPException(status_code=401, detail="Autenticação necessária")
        token = token_encaminhado.removeprefix("Bearer ")
    elif credenciais is None:
        raise HTTPException(status_code=401, detail="Autenticação necessária")
    else:
        token = credenciais.credentials

    try:
        usuario = id_token.verify_token(
            token,
            GoogleRequest(),
            audience=FIREBASE_PROJECT_ID,
            certs_url=FIREBASE_ID_TOKEN_CERTIFICATES_URL,
        )
    except (ValueError, GoogleAuthError):
        raise HTTPException(status_code=401, detail="Token inválido ou expirado")

    emissor_esperado = f"https://securetoken.google.com/{FIREBASE_PROJECT_ID}"
    if usuario.get("iss") != emissor_esperado:
        raise HTTPException(status_code=401, detail="Token de outro projeto Firebase")

    if usuario.get("email") != EMAIL_AUTORIZADO:
        raise HTTPException(status_code=403, detail="Usuário não autorizado")

    if usuario.get("email_verified") is not True:
        raise HTTPException(status_code=403, detail="E-mail não verificado")

    informacoes_firebase = usuario.get("firebase", {})
    if informacoes_firebase.get("sign_in_provider") != "google.com":
        raise HTTPException(status_code=403, detail="Login Google obrigatório")

    return usuario


@app.get("/")
def frontend() -> FileResponse:
    return FileResponse(BASE_DIR / "frontend" / "frontend.html")


@app.get("/firebase-config")
def configuracao_firebase() -> dict:
    return {
        "apiKey": os.getenv("FIREBASE_API_KEY", ""),
        "authDomain": os.getenv("FIREBASE_AUTH_DOMAIN", ""),
        "projectId": FIREBASE_PROJECT_ID,
        "appId": os.getenv("FIREBASE_APP_ID", ""),
        "gatewayUrl": os.getenv("GATEWAY_URL", ""),
    }


@app.get("/me")
def usuario_atual(usuario: dict = Depends(verificar_usuario)) -> dict:
    uid = usuario.get("user_id")
    if uid is None or uid == "":
        uid = usuario.get("sub")

    if uid is None or uid == "":
        raise HTTPException(status_code=401, detail="Token sem identificador de usuário")

    return {"email": usuario["email"], "uid": uid}


@app.post("/jobs")
def criar_job(
    request: JobRequest,
    usuario: dict = Depends(verificar_usuario),
) -> dict:
    if request.quantity < 1 or request.quantity > 1000:
        raise HTTPException(
            status_code=422,
            detail="Quantidade deve estar entre 1 e 1000",
        )

    job_id = str(uuid.uuid4())
    transacoes = []
    i = 0

    while i < request.quantity:

        i = i + 1

        valor_centavos = random.randint(1000, 50000)

        transacao = {
            "transaction_id": str(uuid.uuid4()),
            "job_id": job_id,
            "cliente": random.choice(
                ["Joao", "Maria", "Pedro", "Ana"]
            ),
            "valor": f"{valor_centavos / 100:.2f}",
            "regiao": random.choice(
                ["MG", "SP", "RJ", "BA"]
            ),
            "status": random.choice(
                ["APPROVED", "REJECTED"]
            ),
        }

        transacoes.append(transacao)

    try:
        resultado_publicacao = publicar_transacoes(transacoes, job_id)
    except Exception as falha:
        raise HTTPException(
            status_code=503,
            detail={
                "mensagem": "Não foi possível iniciar a publicação no Pub/Sub.",
                "job_id": job_id,
                "mensagens_geradas": len(transacoes),
                "mensagens_publicadas": 0,
                "tipo_erro": type(falha).__name__,
            },
        ) from falha

    if len(resultado_publicacao["falhas_publicacao"]) > 0:
        raise HTTPException(
            status_code=502,
            detail={
                "mensagem": "A publicação terminou parcialmente. Mensagens confirmadas não foram desfeitas.",
                "job_id": job_id,
                "status": "publicacao_parcial",
                "mensagens_geradas": len(transacoes),
                "mensagens_publicadas": resultado_publicacao["mensagens_publicadas"],
                "falhas": len(resultado_publicacao["falhas_publicacao"]),
                "tipos_de_erro": resultado_publicacao["falhas_publicacao"][:3],
            },
        )

    return {
        "job_id": job_id,
        "status": "publicacao_confirmada",
        "mensagens_geradas": len(transacoes),
        "mensagens_publicadas": resultado_publicacao["mensagens_publicadas"],
        "topico": resultado_publicacao["topico"],
        "mensagem_ids_amostra": resultado_publicacao["mensagem_ids"][:3],
        "aviso": "O Pub/Sub confirmou o recebimento; isso não confirma processamento por um consumidor.",
        "amostra": transacoes[:3],
    }


if __name__ == "__main__":
    main()

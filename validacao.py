import json
from decimal import Decimal, InvalidOperation
from uuid import UUID


def validar_transacao(mensagem: bytes) -> dict:
    transacao = json.loads(mensagem)
    if isinstance(transacao, dict) is False:
        raise ValueError("Objeto JSON esperado")
    for campo in ("transaction_id", "job_id", "cliente", "valor", "regiao", "status"):
        if isinstance(transacao.get(campo), str) is False or transacao[campo].strip() == "":
            raise ValueError(f"Campo invalido: {campo}")
    for campo in ("transaction_id", "job_id"):
        transacao[campo] = str(UUID(transacao[campo]))
    if transacao["regiao"] not in ("MG", "SP", "RJ", "BA"):
        raise ValueError("Regiao invalida")
    if transacao["status"] not in ("APPROVED", "REJECTED"):
        raise ValueError("Status invalido")
    try:
        valor = Decimal(transacao["valor"])
        if valor.is_finite() is False or valor <= 0 or valor >= Decimal("10000000000000000"):
            raise ValueError("Valor fora dos limites")
        if valor.quantize(Decimal("0.01")) != valor:
            raise ValueError("Valor com mais de duas casas decimais")
    except InvalidOperation as falha:
        raise ValueError("Valor invalido") from falha
    return {**{campo: transacao[campo] for campo in ("transaction_id", "job_id", "cliente", "regiao", "status")},
            "valor": format(valor, ".2f")}

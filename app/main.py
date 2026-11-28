import logging
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError, TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException

from app.api.routes import router
from app.application.contracts import ErrorResponse
from app.domain.rules import BusinessError
from app.infrastructure.database import engine
from app.infrastructure.models import utcnow

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("raizes.requests")
error_responses = {
    codigo_da_falha: {"model": ErrorResponse}
    for codigo_da_falha in [400, 401, 403, 404, 409, 422, 503]
}
app = FastAPI(
    title="Raízes do Nordeste",
    version="0.1.0",
    description="API do projeto Raízes do Nordeste. Permite consultar o cardápio, criar pedidos e simular pagamentos. Valores em dinheiro são enviados como texto, por exemplo: 12.50.",
    responses=error_responses,
)
app.include_router(router)


def error(chamada_http, codigo_http, codigo_da_falha, recado_da_falha, campos_com_problema=None):
    cabecalhos_da_resposta = {"WWW-Authenticate": "Bearer"} if codigo_http == 401 else {}
    return JSONResponse(
        status_code=codigo_http,
        headers=cabecalhos_da_resposta,
        content={
            "error": codigo_da_falha,
            "message": recado_da_falha,
            "details": campos_com_problema or [],
            "timestamp": utcnow().isoformat(),
            "path": chamada_http.url.path,
            "requestId": chamada_http.state.request_id,
        },
    )


@app.middleware("http")
async def trace(chamada_http: Request, call_next):
    chamada_http.state.request_id = str(uuid4())
    inicio_da_chamada = perf_counter()
    try:
        resposta_http = await call_next(chamada_http)
    except Exception:
        # O log guarda a referência da falha, sem copiar os dados enviados pelo usuário.
        log.error("request_id=%s unexpected_error", chamada_http.state.request_id)
        resposta_http = error(
            chamada_http, 500, "ERRO_INTERNO", "Não foi possível concluir a solicitação."
        )
    tempo_da_chamada = round((perf_counter() - inicio_da_chamada) * 1000, 2)
    resposta_http.headers["X-Request-ID"] = chamada_http.state.request_id
    resposta_http.headers["Server-Timing"] = f"app;dur={tempo_da_chamada}"
    rota_atendida = chamada_http.scope.get("route")
    log.info(
        "request_id=%s method=%s route=%s status=%s duration_ms=%s",
        chamada_http.state.request_id,
        chamada_http.method,
        getattr(rota_atendida, "path", "unmatched"),
        resposta_http.status_code,
        tempo_da_chamada,
    )
    return resposta_http


@app.exception_handler(BusinessError)
async def business_error(chamada_http, falha_recebida):
    return error(chamada_http, falha_recebida.status, falha_recebida.code, falha_recebida.message)


@app.exception_handler(RequestValidationError)
async def validation_error(chamada_http, falha_recebida):
    # Informa o campo com problema sem repetir a senha ou outros dados enviados.
    campos_com_problema = [
        {"field": ".".join(map(str, campo_rejeitado["loc"])), "issue": campo_rejeitado["type"]}
        for campo_rejeitado in falha_recebida.errors()
    ]
    return error(
        chamada_http, 422, "DADOS_INVALIDOS", "Confira os campos informados.", campos_com_problema
    )


@app.exception_handler(IntegrityError)
async def integrity_error(chamada_http, falha_recebida):
    return error(
        chamada_http, 409, "CONFLITO_DE_DADOS", "A alteração conflita com os dados existentes."
    )


@app.exception_handler(PoolTimeout)
@app.exception_handler(DBAPIError)
async def database_error(chamada_http, falha_recebida):
    log.warning(
        "request_id=%s database_error_type=%s",
        chamada_http.state.request_id,
        type(falha_recebida).__name__,
    )
    return error(
        chamada_http, 503, "BANCO_INDISPONIVEL", "Não foi possível acessar o banco neste momento."
    )


@app.exception_handler(HTTPException)
async def http_error(chamada_http, falha_recebida):
    return error(
        chamada_http,
        falha_recebida.status_code,
        "REQUISICAO_INVALIDA",
        "Rota ou método indisponível.",
    )


@app.get("/health/live", tags=["Saúde"])
def live():
    return {"status": "ok"}


@app.get("/health/ready", tags=["Saúde"])
def ready():
    with engine.connect() as conexao_de_verificacao:
        conexao_de_verificacao.execute(text("SELECT 1"))
    return {"status": "ready"}

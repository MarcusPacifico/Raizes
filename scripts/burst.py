"""Dispara 250 criações de pedido e solicita o cancelamento ao terminar."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import threading
from time import perf_counter
from uuid import uuid4

import httpx
from sqlalchemy import select

from app.infrastructure.database import SessionLocal
from app.infrastructure.models import User
from app.infrastructure.security import issue_token


def main():
    with SessionLocal() as sessao_da_rede:
        clientes_de_carga = list(
            sessao_da_rede.scalars(
                select(User.id)
                .where(User.email.like("carga%@demo.example.com"))
                .order_by(User.id)
                .limit(250)
            )
        )
    if len(clientes_de_carga) != 250:
        raise SystemExit("Prepare 250 usuários de carga no banco local.")
    tokens_dos_clientes = [issue_token(id_cliente_carga) for id_cliente_carga in clientes_de_carga]
    largada_das_compras = threading.Barrier(251)
    with httpx.Client(
        base_url=os.environ.get("API_BASE_URL", "http://127.0.0.1:8000"),
        timeout=30,
        limits=httpx.Limits(max_connections=250, max_keepalive_connections=250),
    ) as cliente_http:

        def buy(token_da_compra):
            largada_das_compras.wait(timeout=30)
            inicio_da_compra = perf_counter()
            try:
                resposta_da_compra = cliente_http.post(
                    "/api/pedidos",
                    headers={
                        "Authorization": "Bearer " + token_da_compra,
                        "Idempotency-Key": "burst-" + str(uuid4()),
                    },
                    json={
                        "unidadeId": 1,
                        "canalPedido": "WEB",
                        "itens": [{"produtoId": 1, "quantidade": 1}],
                    },
                )
                id_pedido_criado = (
                    resposta_da_compra.json().get("id")
                    if resposta_da_compra.status_code == 201
                    else None
                )
                return (
                    resposta_da_compra.status_code,
                    (perf_counter() - inicio_da_compra) * 1000,
                    id_pedido_criado,
                    token_da_compra,
                )
            except httpx.HTTPError:
                return (
                    "transport_error",
                    (perf_counter() - inicio_da_compra) * 1000,
                    None,
                    token_da_compra,
                )

        with ThreadPoolExecutor(max_workers=250) as grupo_de_compras:
            compras_disparadas = [
                grupo_de_compras.submit(buy, token_da_compra)
                for token_da_compra in tokens_dos_clientes
            ]
            largada_das_compras.wait(timeout=30)
            retornos_da_rajada = [
                compra_disparada.result() for compra_disparada in compras_disparadas
            ]

        def cleanup(retorno_da_compra):
            codigo_da_compra, _, id_pedido_limpeza, token_da_compra = retorno_da_compra
            if id_pedido_limpeza:
                return cliente_http.post(
                    f"/api/pedidos/{id_pedido_limpeza}/cancelamentos",
                    json={},
                    headers={"Authorization": "Bearer " + token_da_compra},
                ).status_code
            return None

        with ThreadPoolExecutor(max_workers=25) as grupo_de_compras:
            codigos_dos_cancelamentos = list(grupo_de_compras.map(cleanup, retornos_da_rajada))
    tempos_das_compras = sorted(retorno_da_compra[1] for retorno_da_compra in retornos_da_rajada)
    resumo_da_rajada = {
        "scenario": "250 criações disparadas por barreira, na mesma unidade/produto",
        "requests": len(retornos_da_rajada),
        "http_codes": dict(
            Counter(str(retorno_da_compra[0]) for retorno_da_compra in retornos_da_rajada)
        ),
        "p95_ms": round(tempos_das_compras[math.ceil(len(tempos_das_compras) * 0.95) - 1], 2),
        "max_ms": round(max(tempos_das_compras), 2),
        "cleanup_http_codes": dict(
            Counter(
                str(codigo_da_compra)
                for codigo_da_compra in codigos_dos_cancelamentos
                if codigo_da_compra is not None
            )
        ),
        "note": "Rajada de criação; não representa 250 pagamentos. Latência inclui filas do gerador e servidor. Os pedidos criados foram cancelados na limpeza.",
    }
    arquivo_da_rajada = Path("carga/resultados/burst250.json")
    arquivo_da_rajada.parent.mkdir(parents=True, exist_ok=True)
    arquivo_da_rajada.write_text(
        json.dumps(resumo_da_rajada, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(resumo_da_rajada, ensure_ascii=False, indent=2))
    if resumo_da_rajada["http_codes"] != {"201": 250} or resumo_da_rajada["cleanup_http_codes"] != {
        "200": 250
    }:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

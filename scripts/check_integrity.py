"""Verifica invariantes após o ensaio, sem modificar dados."""

import json
from pathlib import Path

from sqlalchemy import text

from app.infrastructure.database import engine


def check():
    conferencias_do_banco = {
        "estoques_invalidos": "SELECT count(*) FROM estoques WHERE quantidade < 0 OR reserva < 0 OR reserva > quantidade",
        "pagamentos_aprovados_duplicados": "SELECT count(*) FROM (SELECT pedido_id FROM tentativas_pagamento WHERE tipo='PAGAMENTO' AND status='APROVADO' GROUP BY pedido_id HAVING count(*)>1) x",
        "estornos_aprovados_duplicados": "SELECT count(*) FROM (SELECT pedido_id FROM tentativas_pagamento WHERE tipo='ESTORNO' AND status='APROVADO' GROUP BY pedido_id HAVING count(*)>1) x",
        "operacoes_pendentes": "SELECT count(*) FROM pedidos WHERE operation_id IS NOT NULL",
        "tentativas_processando": "SELECT count(*) FROM tentativas_pagamento WHERE status='PROCESSANDO'",
        "pedidos_sem_itens_ou_total_incorreto": "SELECT count(*) FROM pedidos p LEFT JOIN (SELECT pedido_id,sum(quantidade*preco_unitario) total FROM itens_pedido GROUP BY pedido_id) i ON i.pedido_id=p.id WHERE i.total IS NULL OR i.total<>p.total",
        "pedidos_liberados_sem_aprovacao": "SELECT count(*) FROM pedidos p WHERE p.status IN ('RECEBIDO','EM_PREPARO','PRONTO','ENTREGUE') AND NOT EXISTS (SELECT 1 FROM tentativas_pagamento t WHERE t.pedido_id=p.id AND t.tipo='PAGAMENTO' AND t.status='APROVADO')",
        "reserva_divergente_dos_pedidos": "SELECT count(*) FROM estoques e LEFT JOIN (SELECT p.unidade_id,i.produto_id,sum(i.quantidade) quantidade FROM pedidos p JOIN itens_pedido i ON i.pedido_id=p.id WHERE p.status='AGUARDANDO_PAGAMENTO' GROUP BY p.unidade_id,i.produto_id) r ON r.unidade_id=e.unidade_id AND r.produto_id=e.produto_id WHERE e.reserva<>coalesce(r.quantidade,0)",
        "saldo_divergente_das_movimentacoes_seed": "SELECT count(*) FROM estoques e LEFT JOIN (SELECT unidade_id,produto_id,sum(quantidade_movimentada) quantidade_movimentada FROM movimentacoes_estoque GROUP BY unidade_id,produto_id) m ON m.unidade_id=e.unidade_id AND m.produto_id=e.produto_id WHERE e.produto_id IN (1,2,3) AND e.unidade_id IN (1,2) AND e.quantidade<>10000+coalesce(m.quantidade_movimentada,0)",
    }
    with engine.connect() as conexao_da_conferencia:
        resultado_da_conferencia = {
            nome_da_conferencia: conexao_da_conferencia.scalar(text(consulta_de_conferencia))
            for nome_da_conferencia, consulta_de_conferencia in conferencias_do_banco.items()
        }
        resultado_da_conferencia["pedidos_totais"] = conexao_da_conferencia.scalar(
            text("SELECT count(*) FROM pedidos")
        )
        resultado_da_conferencia["aprovacoes_totais"] = conexao_da_conferencia.scalar(
            text(
                "SELECT count(*) FROM tentativas_pagamento WHERE tipo='PAGAMENTO' AND status='APROVADO'"
            )
        )
    resultado_da_conferencia["nota_saldo_seed"] = (
        "A comparação com 10000 aplica-se apenas às seis ofertas iniciais do seed desta execução."
    )
    arquivo_da_conferencia = Path("carga/resultados/integrity.json")
    arquivo_da_conferencia.parent.mkdir(parents=True, exist_ok=True)
    arquivo_da_conferencia.write_text(
        json.dumps(resultado_da_conferencia, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    divergencias_encontradas = {
        indicador_verificado: resultado_da_conferencia[indicador_verificado]
        for indicador_verificado in conferencias_do_banco
        if resultado_da_conferencia[indicador_verificado] != 0
    }
    print(json.dumps(resultado_da_conferencia, ensure_ascii=False, indent=2))
    return divergencias_encontradas


if __name__ == "__main__":
    raise SystemExit(1 if check() else 0)

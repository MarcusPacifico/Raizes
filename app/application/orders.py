import hashlib
import json
from collections import Counter
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from app.application.access import check_order, check_unit, require_role
from app.application.contracts import OrderInput
from app.domain.rules import BusinessError, Outcome, Role, Status, validate_transition
from app.infrastructure.config import settings
from app.infrastructure.gateway import MockGateway
from app.infrastructure.models import (
    Audit,
    Order,
    OrderItem,
    PaymentAttempt,
    Product,
    Stock,
    StockMovement,
    Unit,
    User,
    utcnow,
)


def audit(
    sessao_da_rede, id_responsavel, id_unidade, acao_registrada, alvo_da_acao, registro_da_chamada
):
    sessao_da_rede.add(
        Audit(
            responsavel_id=id_responsavel,
            unidade_id=id_unidade,
            acao=acao_registrada,
            recurso_alterado=alvo_da_acao,
            id_requisicao=registro_da_chamada,
        )
    )


def get_order(
    sessao_da_rede: Session, id_pedido: int, responsavel_pelo_pedido: User, bloquear_pedido=False
):
    busca_pedido = select(Order).where(Order.id == id_pedido)
    if bloquear_pedido:
        busca_pedido = busca_pedido.with_for_update()
    pedido_em_atendimento = sessao_da_rede.scalar(
        busca_pedido.execution_options(populate_existing=True)
    )
    if not pedido_em_atendimento:
        raise BusinessError("NAO_ENCONTRADO", "Pedido não encontrado.", 404)
    check_order(responsavel_pelo_pedido, pedido_em_atendimento)
    return pedido_em_atendimento


def present(pedido_em_atendimento: Order):
    return {
        "id": pedido_em_atendimento.id,
        "unidadeId": pedido_em_atendimento.unidade_id,
        "clienteId": pedido_em_atendimento.cliente_id,
        "canalPedido": pedido_em_atendimento.canal,
        "status": pedido_em_atendimento.status,
        "total": str(pedido_em_atendimento.total),
        "expiraEm": pedido_em_atendimento.expira_em,
        "criadoEm": pedido_em_atendimento.criado_em,
        "itens": [
            {
                "produtoId": item_reservado.produto_id,
                "quantidade": item_reservado.quantidade,
                "precoUnitario": str(item_reservado.preco_unitario),
            }
            for item_reservado in pedido_em_atendimento.items
        ],
    }


def lock_stocks(sessao_da_rede, pedido_em_atendimento):
    # Bloqueia os produtos sempre na mesma ordem para evitar espera cruzada entre pedidos.
    return {
        linha_de_estoque.produto_id: linha_de_estoque
        for linha_de_estoque in sessao_da_rede.scalars(
            select(Stock)
            .where(
                Stock.unidade_id == pedido_em_atendimento.unidade_id,
                Stock.produto_id.in_(
                    [item_reservado.produto_id for item_reservado in pedido_em_atendimento.items]
                ),
            )
            .order_by(Stock.produto_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    }


def compensate(sessao_da_rede, pedido_em_atendimento, pedido_foi_pago, id_operador):
    if pedido_foi_pago and pedido_em_atendimento.status in (
        Status.EM_PREPARO, Status.PRONTO, Status.ENTREGUE
    ):
        # O estorno resolve a cobrança, mas alimento preparado não volta ao estoque.
        pedido_em_atendimento.status = Status.CANCELADO
        return
    estoque_por_produto = lock_stocks(sessao_da_rede, pedido_em_atendimento)
    for item_da_compra in pedido_em_atendimento.items:
        saldo_da_unidade = estoque_por_produto[item_da_compra.produto_id]
        if pedido_foi_pago:
            saldo_da_unidade.quantidade += item_da_compra.quantidade
            sessao_da_rede.add(
                StockMovement(
                    unidade_id=pedido_em_atendimento.unidade_id,
                    produto_id=item_da_compra.produto_id,
                    pedido_id=pedido_em_atendimento.id,
                    responsavel_id=id_operador,
                    quantidade_movimentada=item_da_compra.quantidade,
                    saldo_posmovimentacao=saldo_da_unidade.quantidade,
                    motivo="ESTORNO_ANTES_DO_PREPARO",
                )
            )
        else:
            saldo_da_unidade.reserva -= item_da_compra.quantidade
    pedido_em_atendimento.status = Status.CANCELADO


def create_order(
    sessao_da_rede: Session,
    responsavel_pelo_pedido: User,
    dados_da_compra: OrderInput,
    chave_da_compra: str,
    registro_da_chamada: str,
):
    require_role(responsavel_pelo_pedido, Role.CLIENTE, Role.ATENDENTE, Role.ADMIN)
    if responsavel_pelo_pedido.cargo == Role.CLIENTE:
        if (
            dados_da_compra.clienteId is not None
            and dados_da_compra.clienteId != responsavel_pelo_pedido.id
        ):
            raise BusinessError(
                "SEM_PERMISSAO", "Não é permitido comprar em nome de outro cliente.", 403
            )
        id_cliente_da_compra = responsavel_pelo_pedido.id
    else:
        check_unit(responsavel_pelo_pedido, dados_da_compra.unidadeId)
        id_cliente_da_compra = dados_da_compra.clienteId
    cliente_da_compra = (
        sessao_da_rede.get(User, id_cliente_da_compra) if id_cliente_da_compra else None
    )
    if (
        not cliente_da_compra
        or not cliente_da_compra.ativo
        or cliente_da_compra.cargo != Role.CLIENTE
    ):
        raise BusinessError("CLIENTE_INVALIDO", "Informe um cliente ativo.", 404)
    unidades_por_produto = Counter()
    for item_da_compra in dados_da_compra.itens:
        unidades_por_produto[item_da_compra.produtoId] += item_da_compra.quantidade
    resumo_da_compra = {
        "unidade": dados_da_compra.unidadeId,
        "cliente": id_cliente_da_compra,
        "canal": dados_da_compra.canalPedido,
        "itens": sorted(unidades_por_produto.items()),
    }
    assinatura_da_compra = hashlib.sha256(
        json.dumps(resumo_da_compra, sort_keys=True).encode()
    ).hexdigest()
    # Reenvios com a mesma chave aguardam a primeira criação, evitando pedido duplicado.
    from sqlalchemy import text

    bloqueio_da_chave = int.from_bytes(
        hashlib.sha256(f"{responsavel_pelo_pedido.id}:{chave_da_compra}".encode()).digest()[:8],
        "big",
        signed=True,
    )
    sessao_da_rede.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": bloqueio_da_chave})
    pedido_ja_registrado = sessao_da_rede.scalar(
        select(Order).where(
            Order.responsavel_id == responsavel_pelo_pedido.id, Order.idempotency_key == chave_da_compra
        )
    )
    if pedido_ja_registrado:
        if pedido_ja_registrado.fingerprint != assinatura_da_compra:
            raise BusinessError("CHAVE_REUTILIZADA", "A chave já foi usada com outro conteúdo.")
        sessao_da_rede.commit()
        return pedido_ja_registrado, False
    unidade_escolhida = sessao_da_rede.get(Unit, dados_da_compra.unidadeId)
    if not unidade_escolhida or not unidade_escolhida.ativo:
        raise BusinessError("UNIDADE_INVALIDA", "Unidade não encontrada ou inativa.", 404)
    estoque_por_produto = list(
        sessao_da_rede.scalars(
            select(Stock)
            .where(
                Stock.unidade_id == unidade_escolhida.id, Stock.produto_id.in_(unidades_por_produto)
            )
            .order_by(Stock.produto_id)
            .with_for_update()
        )
    )
    if len(estoque_por_produto) != len(unidades_por_produto):
        raise BusinessError("PRODUTO_INVALIDO", "Produto não pertence ao cardápio da unidade.", 404)
    produtos_ativos = set(
        sessao_da_rede.scalars(
            select(Product.id).where(Product.id.in_(unidades_por_produto), Product.ativo.is_(True))
        )
    )
    pedido_em_atendimento = Order(
        unidade_id=unidade_escolhida.id,
        cliente_id=id_cliente_da_compra,
        responsavel_id=responsavel_pelo_pedido.id,
        canal=dados_da_compra.canalPedido,
        idempotency_key=chave_da_compra,
        fingerprint=assinatura_da_compra,
        total=0,
        expira_em=utcnow() + timedelta(minutes=settings().reservation_minutes),
    )
    for saldo_da_unidade in estoque_por_produto:
        quantidade_solicitada = unidades_por_produto[saldo_da_unidade.produto_id]
        if not saldo_da_unidade.ativo or saldo_da_unidade.produto_id not in produtos_ativos:
            raise BusinessError("PRODUTO_INATIVO", "Produto indisponível no cardápio.")
        if saldo_da_unidade.quantidade - saldo_da_unidade.reserva < quantidade_solicitada:
            raise BusinessError("ESTOQUE_INSUFICIENTE", "Não há estoque disponível para os itens.")
        saldo_da_unidade.reserva += quantidade_solicitada
        pedido_em_atendimento.items.append(
            OrderItem(
                produto_id=saldo_da_unidade.produto_id,
                quantidade=quantidade_solicitada,
                preco_unitario=saldo_da_unidade.preco,
            )
        )
        pedido_em_atendimento.total += saldo_da_unidade.preco * quantidade_solicitada
    sessao_da_rede.add(pedido_em_atendimento)
    sessao_da_rede.flush()
    audit(
        sessao_da_rede,
        responsavel_pelo_pedido.id,
        unidade_escolhida.id,
        "PEDIDO_CRIADO",
        f"pedido:{pedido_em_atendimento.id}",
        registro_da_chamada,
    )
    sessao_da_rede.commit()
    return pedido_em_atendimento, True


def finalize_attempt(
    sessao_da_rede: Session,
    referencia_financeira: str,
    retorno_financeiro: Outcome,
    registro_da_chamada: str,
):
    tentativa_financeira = sessao_da_rede.get(PaymentAttempt, referencia_financeira)
    pedido_em_atendimento = sessao_da_rede.scalar(
        select(Order)
        .where(Order.id == tentativa_financeira.pedido_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    sessao_da_rede.refresh(tentativa_financeira)
    if tentativa_financeira.status != "PROCESSANDO":
        sessao_da_rede.commit()
        return pedido_em_atendimento, tentativa_financeira
    if pedido_em_atendimento.operation_id != referencia_financeira:
        raise BusinessError("OPERACAO_INCONSISTENTE", "A operação requer conciliação.")
    if retorno_financeiro == Outcome.APROVADO:
        if tentativa_financeira.tipo == "PAGAMENTO":
            estoque_por_produto = lock_stocks(sessao_da_rede, pedido_em_atendimento)
            for item_da_compra in pedido_em_atendimento.items:
                saldo_da_unidade = estoque_por_produto[item_da_compra.produto_id]
                saldo_da_unidade.reserva -= item_da_compra.quantidade
                saldo_da_unidade.quantidade -= item_da_compra.quantidade
                sessao_da_rede.add(
                    StockMovement(
                        unidade_id=pedido_em_atendimento.unidade_id,
                        produto_id=item_da_compra.produto_id,
                        pedido_id=pedido_em_atendimento.id,
                        responsavel_id=tentativa_financeira.responsavel_id,
                        quantidade_movimentada=-item_da_compra.quantidade,
                        saldo_posmovimentacao=saldo_da_unidade.quantidade,
                        motivo="VENDA",
                    )
                )
            pedido_em_atendimento.status = Status.RECEBIDO
        else:
            compensate(sessao_da_rede, pedido_em_atendimento, True, tentativa_financeira.responsavel_id)
    tentativa_financeira.status = retorno_financeiro
    pedido_em_atendimento.operation_id = None
    audit(
        sessao_da_rede,
        tentativa_financeira.responsavel_id,
        pedido_em_atendimento.unidade_id,
        f"{tentativa_financeira.tipo}_{retorno_financeiro}",
        f"pedido:{pedido_em_atendimento.id}",
        registro_da_chamada,
    )
    sessao_da_rede.commit()
    return pedido_em_atendimento, tentativa_financeira


def financial_operation(
    sessao_da_rede: Session,
    responsavel_pelo_pedido: User,
    id_pedido: int,
    retorno_financeiro: Outcome,
    tipo_operacao: str,
    registro_da_chamada: str,
    motivo_cancelamento: str | None = None,
):
    require_role(responsavel_pelo_pedido, Role.CLIENTE, Role.ATENDENTE, Role.GERENTE, Role.ADMIN)
    if tipo_operacao == "PAGAMENTO":
        require_role(responsavel_pelo_pedido, Role.CLIENTE, Role.ATENDENTE, Role.ADMIN)
    pedido_em_atendimento = get_order(
        sessao_da_rede, id_pedido, responsavel_pelo_pedido, bloquear_pedido=True
    )
    if pedido_em_atendimento.operation_id:
        raise BusinessError(
            "OPERACAO_EM_ANDAMENTO", "Já existe uma operação financeira em andamento."
        )
    if tipo_operacao == "PAGAMENTO" and pedido_em_atendimento.status != Status.AGUARDANDO_PAGAMENTO:
        pagamento_ja_aprovado = sessao_da_rede.scalar(
            select(PaymentAttempt).where(
                PaymentAttempt.pedido_id == pedido_em_atendimento.id,
                PaymentAttempt.tipo == tipo_operacao,
                PaymentAttempt.status == "APROVADO",
            )
        )
        if pagamento_ja_aprovado and pedido_em_atendimento.status != Status.CANCELADO:
            sessao_da_rede.commit()
            return pedido_em_atendimento, pagamento_ja_aprovado
        raise BusinessError("PEDIDO_NAO_PAGAVEL", "O pedido não aceita pagamento neste estado.")
    if tipo_operacao == "ESTORNO":
        if pedido_em_atendimento.status == Status.CANCELADO:
            sessao_da_rede.commit()
            return pedido_em_atendimento, None
        if pedido_em_atendimento.status == Status.AGUARDANDO_PAGAMENTO:
            compensate(sessao_da_rede, pedido_em_atendimento, False, responsavel_pelo_pedido.id)
            audit(
                sessao_da_rede,
                responsavel_pelo_pedido.id,
                pedido_em_atendimento.unidade_id,
                "PEDIDO_CANCELADO",
                f"pedido:{pedido_em_atendimento.id}",
                registro_da_chamada,
            )
            sessao_da_rede.commit()
            return pedido_em_atendimento, None
        if pedido_em_atendimento.status != Status.RECEBIDO:
            if responsavel_pelo_pedido.cargo != Role.ADMIN or pedido_em_atendimento.status not in (
                Status.EM_PREPARO, Status.PRONTO, Status.ENTREGUE
            ):
                raise BusinessError(
                    "CANCELAMENTO_NAO_PERMITIDO", "O preparo já começou ou o pedido foi concluído."
                )
            if not motivo_cancelamento or len(motivo_cancelamento.strip()) < 5:
                raise BusinessError(
                    "JUSTIFICATIVA_OBRIGATORIA", "Informe o motivo do estorno administrativo.", 422
                )
            audit(
                sessao_da_rede, responsavel_pelo_pedido.id, pedido_em_atendimento.unidade_id,
                "ESTORNO_ADMINISTRATIVO_SOLICITADO", f"pedido:{pedido_em_atendimento.id}",
                registro_da_chamada,
            )
    elif pedido_em_atendimento.expira_em <= utcnow():
        compensate(sessao_da_rede, pedido_em_atendimento, False, responsavel_pelo_pedido.id)
        audit(
            sessao_da_rede,
            responsavel_pelo_pedido.id,
            pedido_em_atendimento.unidade_id,
            "RESERVA_EXPIRADA",
            f"pedido:{pedido_em_atendimento.id}",
            registro_da_chamada,
        )
        sessao_da_rede.commit()
        raise BusinessError(
            "RESERVA_EXPIRADA", "O prazo de pagamento terminou; faça um novo pedido."
        )
    referencia_financeira = str(uuid4())
    tentativa_financeira = PaymentAttempt(
        id=referencia_financeira,
        pedido_id=pedido_em_atendimento.id,
        tipo=tipo_operacao,
        resultado_esperado=retorno_financeiro,
        responsavel_id=responsavel_pelo_pedido.id,
        motivo=motivo_cancelamento,
    )
    sessao_da_rede.add(tentativa_financeira)
    pedido_em_atendimento.operation_id = referencia_financeira
    sessao_da_rede.commit()
    # Libera o banco antes de aguardar a resposta do pagamento simulado.
    resposta_simulada = MockGateway().execute(referencia_financeira, retorno_financeiro)
    pedido_em_atendimento, tentativa_financeira = finalize_attempt(
        sessao_da_rede, referencia_financeira, resposta_simulada, registro_da_chamada
    )
    if resposta_simulada == Outcome.INDISPONIVEL:
        raise BusinessError(
            "GATEWAY_INDISPONIVEL", "Serviço financeiro temporariamente indisponível.", 503
        )
    return pedido_em_atendimento, tentativa_financeira


def change_status(
    sessao_da_rede, responsavel_pelo_pedido, id_pedido, proxima_etapa, registro_da_chamada
):
    pedido_em_atendimento = get_order(
        sessao_da_rede, id_pedido, responsavel_pelo_pedido, bloquear_pedido=True
    )
    if pedido_em_atendimento.operation_id:
        raise BusinessError("OPERACAO_EM_ANDAMENTO", "Aguarde a conclusão da operação financeira.")
    validate_transition(pedido_em_atendimento.status, proxima_etapa, responsavel_pelo_pedido.cargo)
    pedido_em_atendimento.status = proxima_etapa
    audit(
        sessao_da_rede,
        responsavel_pelo_pedido.id,
        pedido_em_atendimento.unidade_id,
        "STATUS_ALTERADO",
        f"pedido:{pedido_em_atendimento.id}",
        registro_da_chamada,
    )
    sessao_da_rede.commit()
    return pedido_em_atendimento


def expire_reservations(sessao_da_rede: Session):
    pedidos_vencidos = list(
        sessao_da_rede.scalars(
            select(Order)
            .where(
                Order.status == Status.AGUARDANDO_PAGAMENTO,
                Order.expira_em <= utcnow(),
                Order.operation_id.is_(None),
            )
            .order_by(Order.id)
            .limit(100)
            .with_for_update(skip_locked=True)
        )
    )
    produtos_com_reserva = sorted(
        {
            (pedido_vencido.unidade_id, item_reservado.produto_id)
            for pedido_vencido in pedidos_vencidos
            for item_reservado in pedido_vencido.items
        }
    )
    if produtos_com_reserva:
        # Usa a mesma ordem de bloqueio ao liberar vários pedidos vencidos.
        list(
            sessao_da_rede.scalars(
                select(Stock)
                .where(tuple_(Stock.unidade_id, Stock.produto_id).in_(produtos_com_reserva))
                .order_by(Stock.unidade_id, Stock.produto_id)
                .with_for_update()
            )
        )
    for pedido_em_atendimento in pedidos_vencidos:
        compensate(sessao_da_rede, pedido_em_atendimento, False, None)
        audit(
            sessao_da_rede,
            None,
            pedido_em_atendimento.unidade_id,
            "RESERVA_EXPIRADA",
            f"pedido:{pedido_em_atendimento.id}",
            str(uuid4()),
        )
    sessao_da_rede.commit()
    return len(pedidos_vencidos)

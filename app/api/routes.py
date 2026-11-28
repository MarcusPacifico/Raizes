from typing import Annotated

from fastapi import APIRouter, Header, Query, Request, Response
from sqlalchemy import select

from app.api.dependencies import Actor, DB
from app.application.access import check_unit, require_role
from app.application.contracts import (
    CancellationInput,
    Login,
    MovementInput,
    NameInput,
    OfferInput,
    OrderInput,
    PaymentInput,
    Register,
    StatusInput,
)
from app.application.orders import (
    audit,
    change_status,
    create_order,
    financial_operation,
    get_order,
    present,
)
from app.domain.rules import BusinessError, Channel, Outcome, Role, Status
from app.infrastructure.config import settings
from app.infrastructure.models import (
    Audit,
    Order,
    PaymentAttempt,
    Product,
    Stock,
    StockMovement,
    Unit,
    User,
)
from app.infrastructure.security import DUMMY_HASH, issue_token, password_hash
from app.application.contracts import (
    UserOut,
    TokenOut,
    UnitOut,
    MenuOut,
    StockOut,
    OfferOut,
    OrderOut,
    FinancialOut,
    AttemptOut,
    AuditOut,
    PageOut,
)

router = APIRouter(prefix="/api")
Page = Annotated[int, Query(ge=1)]
Limit = Annotated[int, Query(ge=1, le=100)]


def user_view(conta_cliente):
    return {
        "id": conta_cliente.id,
        "nome": conta_cliente.nome,
        "perfil": conta_cliente.cargo,
        "unidadeId": conta_cliente.unidade_id,
    }


def page_rows(sessao_da_rede, consulta_da_unidade, page, limit):
    registros_da_pagina = list(
        sessao_da_rede.scalars(consulta_da_unidade.offset((page - 1) * limit).limit(limit + 1))
    )
    return registros_da_pagina[:limit], len(registros_da_pagina) > limit


def result_page(itens_da_pagina, page, limit, existe_proxima_pagina):
    return {
        "items": itens_da_pagina,
        "page": page,
        "limit": limit,
        "hasMore": existe_proxima_pagina,
    }


def check_simulation(resultado_simulado):
    if settings().environment != "development":
        raise BusinessError(
            "MOCK_DESABILITADO", "A integração desta versão é apenas demonstrativa.", 403
        )


@router.post(
    "/usuarios",
    response_model=UserOut,
    tags=["Autenticação"],
    status_code=201,
    summary="Cadastrar cliente",
)
def register(cadastro_recebido: Register, sessao_da_rede: DB, chamada_http: Request):
    if sessao_da_rede.scalar(select(User.id).where(User.email == cadastro_recebido.email)):
        raise BusinessError("EMAIL_CADASTRADO", "O e-mail já está cadastrado.")
    conta_cliente = User(
        nome=cadastro_recebido.nome,
        email=cadastro_recebido.email,
        senha_hash=password_hash.hash(cadastro_recebido.senha),
        cargo=Role.CLIENTE,
    )
    sessao_da_rede.add(conta_cliente)
    sessao_da_rede.flush()
    audit(
        sessao_da_rede,
        conta_cliente.id,
        None,
        "CLIENTE_CADASTRADO",
        f"usuario:{conta_cliente.id}",
        chamada_http.state.request_id,
    )
    sessao_da_rede.commit()
    return user_view(conta_cliente)


@router.post(
    "/auth/login", response_model=TokenOut, tags=["Autenticação"], summary="Entrar e obter token"
)
def login(credenciais_de_entrada: Login, sessao_da_rede: DB, chamada_http: Request):
    conta_cliente = sessao_da_rede.scalar(
        select(User).where(User.email == str(credenciais_de_entrada.email).lower())
    )
    senha_confere = password_hash.verify(
        credenciais_de_entrada.senha, conta_cliente.senha_hash if conta_cliente else DUMMY_HASH
    )
    if not conta_cliente or not senha_confere or not conta_cliente.ativo:
        raise BusinessError("CREDENCIAIS_INVALIDAS", "E-mail ou senha inválidos.", 401)
    audit(
        sessao_da_rede,
        conta_cliente.id,
        conta_cliente.unidade_id,
        "LOGIN",
        f"usuario:{conta_cliente.id}",
        chamada_http.state.request_id,
    )
    sessao_da_rede.commit()
    return {
        "accessToken": issue_token(conta_cliente.id),
        "tokenType": "Bearer",
        "expiresIn": settings().token_minutes * 60,
        "user": user_view(conta_cliente),
    }


@router.get(
    "/usuarios/me",
    response_model=UserOut,
    tags=["Autenticação"],
    summary="Consultar o próprio perfil",
)
def me(usuario_da_rede: Actor, sessao_da_rede: DB, chamada_http: Request):
    audit(
        sessao_da_rede,
        usuario_da_rede.id,
        usuario_da_rede.unidade_id,
        "PERFIL_CONSULTADO",
        f"usuario:{usuario_da_rede.id}",
        chamada_http.state.request_id,
    )
    sessao_da_rede.commit()
    return user_view(usuario_da_rede)


@router.get(
    "/unidades",
    response_model=PageOut[UnitOut],
    tags=["Catálogo"],
    summary="Consultar unidades ativas",
)
def units(sessao_da_rede: DB, page: Page = 1, limit: Limit = 20):
    registros_da_pagina, existe_proxima_pagina = page_rows(
        sessao_da_rede, select(Unit).where(Unit.ativo.is_(True)).order_by(Unit.id), page, limit
    )
    pagina_consultada = result_page(
        [
            {"id": unidade_listada.id, "nome": unidade_listada.nome}
            for unidade_listada in registros_da_pagina
        ],
        page,
        limit,
        existe_proxima_pagina,
    )
    sessao_da_rede.commit()
    return pagina_consultada


@router.post(
    "/unidades",
    response_model=UnitOut,
    tags=["Administração"],
    status_code=201,
    summary="Cadastrar unidade",
)
def add_unit(
    dados_recebidos: NameInput, sessao_da_rede: DB, usuario_da_rede: Actor, chamada_http: Request
):
    require_role(usuario_da_rede, Role.ADMIN)
    unidade_da_rede = Unit(nome=dados_recebidos.nome)
    sessao_da_rede.add(unidade_da_rede)
    sessao_da_rede.flush()
    audit(
        sessao_da_rede,
        usuario_da_rede.id,
        unidade_da_rede.id,
        "UNIDADE_CRIADA",
        f"unidade:{unidade_da_rede.id}",
        chamada_http.state.request_id,
    )
    sessao_da_rede.commit()
    return {"id": unidade_da_rede.id, "nome": unidade_da_rede.nome}


@router.post(
    "/produtos",
    response_model=UnitOut,
    tags=["Administração"],
    status_code=201,
    summary="Cadastrar produto",
)
def add_product(
    dados_recebidos: NameInput, sessao_da_rede: DB, usuario_da_rede: Actor, chamada_http: Request
):
    require_role(usuario_da_rede, Role.ADMIN)
    produto_do_cardapio = Product(nome=dados_recebidos.nome)
    sessao_da_rede.add(produto_do_cardapio)
    sessao_da_rede.flush()
    audit(
        sessao_da_rede,
        usuario_da_rede.id,
        None,
        "PRODUTO_CRIADO",
        f"produto:{produto_do_cardapio.id}",
        chamada_http.state.request_id,
    )
    sessao_da_rede.commit()
    return {"id": produto_do_cardapio.id, "nome": produto_do_cardapio.nome}


@router.put(
    "/unidades/{unit_id}/cardapio/{product_id}",
    response_model=OfferOut,
    tags=["Administração"],
    summary="Alterar preço e oferta no cardápio",
)
def offer(
    unit_id: int,
    product_id: int,
    oferta_recebida: OfferInput,
    sessao_da_rede: DB,
    usuario_da_rede: Actor,
    chamada_http: Request,
):
    require_role(usuario_da_rede, Role.ADMIN, Role.GERENTE)
    check_unit(usuario_da_rede, unit_id)
    if not sessao_da_rede.get(Unit, unit_id) or not sessao_da_rede.get(Product, product_id):
        raise BusinessError("NAO_ENCONTRADO", "Unidade ou produto não encontrado.", 404)
    saldo_da_unidade = sessao_da_rede.scalar(
        select(Stock)
        .where(Stock.unidade_id == unit_id, Stock.produto_id == product_id)
        .with_for_update()
    )
    if not saldo_da_unidade:
        saldo_da_unidade = Stock(
            unidade_id=unit_id,
            produto_id=product_id,
            preco=oferta_recebida.preco,
            quantidade=0,
            reserva=0,
        )
        sessao_da_rede.add(saldo_da_unidade)
    saldo_da_unidade.preco, saldo_da_unidade.ativo = oferta_recebida.preco, oferta_recebida.ativo
    audit(
        sessao_da_rede,
        usuario_da_rede.id,
        unit_id,
        "OFERTA_ALTERADA",
        f"produto:{product_id}",
        chamada_http.state.request_id,
    )
    sessao_da_rede.commit()
    return {
        "produtoId": product_id,
        "unidadeId": unit_id,
        "preco": str(saldo_da_unidade.preco),
        "ativo": saldo_da_unidade.ativo,
    }


@router.get(
    "/unidades/{unit_id}/cardapio",
    response_model=PageOut[MenuOut],
    tags=["Catálogo"],
    summary="Consultar cardápio da unidade",
)
def menu(unit_id: int, sessao_da_rede: DB, page: Page = 1, limit: Limit = 20):
    unidade_da_rede = sessao_da_rede.get(Unit, unit_id)
    if not unidade_da_rede or not unidade_da_rede.ativo:
        raise BusinessError("NAO_ENCONTRADO", "Unidade não encontrada.", 404)
    registros_da_pagina = sessao_da_rede.execute(
        select(Stock, Product.nome)
        .join(Product, Stock.produto_id == Product.id)
        .where(Stock.unidade_id == unit_id, Stock.ativo.is_(True), Product.ativo.is_(True))
        .order_by(Stock.produto_id)
        .offset((page - 1) * limit)
        .limit(limit + 1)
    ).all()
    pagina_consultada = result_page(
        [
            {
                "produtoId": oferta_da_unidade.produto_id,
                "nome": nome_no_cardapio,
                "preco": str(oferta_da_unidade.preco),
                "disponivel": oferta_da_unidade.quantidade - oferta_da_unidade.reserva,
            }
            for oferta_da_unidade, nome_no_cardapio in registros_da_pagina[:limit]
        ],
        page,
        limit,
        len(registros_da_pagina) > limit,
    )
    sessao_da_rede.commit()
    return pagina_consultada


@router.get(
    "/unidades/{unit_id}/estoque",
    response_model=PageOut[StockOut],
    tags=["Estoque"],
    summary="Consultar estoque da unidade",
)
def stocks(
    unit_id: int, sessao_da_rede: DB, usuario_da_rede: Actor, page: Page = 1, limit: Limit = 20
):
    require_role(usuario_da_rede, Role.GERENTE, Role.ADMIN)
    check_unit(usuario_da_rede, unit_id)
    registros_da_pagina, existe_proxima_pagina = page_rows(
        sessao_da_rede,
        select(Stock).where(Stock.unidade_id == unit_id).order_by(Stock.produto_id),
        page,
        limit,
    )
    pagina_consultada = result_page(
        [
            {
                "produtoId": oferta_da_unidade.produto_id,
                "saldo": oferta_da_unidade.quantidade,
                "reservado": oferta_da_unidade.reserva,
                "disponivel": oferta_da_unidade.quantidade - oferta_da_unidade.reserva,
            }
            for oferta_da_unidade in registros_da_pagina
        ],
        page,
        limit,
        existe_proxima_pagina,
    )
    sessao_da_rede.commit()
    return pagina_consultada


@router.post(
    "/unidades/{unit_id}/estoque/{product_id}/movimentacoes",
    response_model=StockOut,
    tags=["Estoque"],
    status_code=201,
    summary="Registrar entrada ou saída de estoque",
)
def move_stock(
    unit_id: int,
    product_id: int,
    ajuste_recebido: MovementInput,
    sessao_da_rede: DB,
    usuario_da_rede: Actor,
    chamada_http: Request,
):
    require_role(usuario_da_rede, Role.GERENTE, Role.ADMIN)
    check_unit(usuario_da_rede, unit_id)
    saldo_da_unidade = sessao_da_rede.scalar(
        select(Stock)
        .where(Stock.unidade_id == unit_id, Stock.produto_id == product_id)
        .with_for_update()
    )
    if not saldo_da_unidade:
        raise BusinessError("NAO_ENCONTRADO", "Estoque não encontrado.", 404)
    if saldo_da_unidade.quantidade + ajuste_recebido.quantidade < saldo_da_unidade.reserva:
        raise BusinessError("ESTOQUE_INSUFICIENTE", "A saída compromete o saldo reservado.")
    saldo_da_unidade.quantidade += ajuste_recebido.quantidade
    ajuste_do_estoque = StockMovement(
        unidade_id=unit_id,
        produto_id=product_id,
        responsavel_id=usuario_da_rede.id,
        quantidade_movimentada=ajuste_recebido.quantidade,
        saldo_posmovimentacao=saldo_da_unidade.quantidade,
        motivo=ajuste_recebido.motivo,
    )
    sessao_da_rede.add(ajuste_do_estoque)
    audit(
        sessao_da_rede,
        usuario_da_rede.id,
        unit_id,
        "ESTOQUE_MOVIMENTADO",
        f"produto:{product_id}",
        chamada_http.state.request_id,
    )
    sessao_da_rede.commit()
    return {
        "produtoId": product_id,
        "saldo": saldo_da_unidade.quantidade,
        "reservado": saldo_da_unidade.reserva,
    }


@router.post(
    "/pedidos",
    response_model=OrderOut,
    tags=["Pedidos"],
    status_code=201,
    summary="Criar pedido e reservar os itens",
    responses={200: {"model": OrderOut, "description": "Pedido já registrado com a mesma chave e os mesmos dados."}},
    description="Cliente compra para si. Atendente registra para cliente ativo da sua unidade; administrador pode registrar em qualquer unidade.",
)
def order_create(
    dados_da_compra: OrderInput,
    sessao_da_rede: DB,
    usuario_da_rede: Actor,
    chamada_http: Request,
    resposta_http: Response,
    chave_da_compra: Annotated[
        str,
        Header(
            alias="Idempotency-Key", min_length=8, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$"
        ),
    ],
):
    pedido_em_atendimento, compra_nova = create_order(
        sessao_da_rede,
        usuario_da_rede,
        dados_da_compra,
        chave_da_compra,
        chamada_http.state.request_id,
    )
    resposta_http.status_code = 201 if compra_nova else 200
    return present(pedido_em_atendimento)


@router.get(
    "/pedidos",
    response_model=PageOut[OrderOut],
    tags=["Pedidos"],
    summary="Consultar pedidos com filtros",
)
def orders(
    sessao_da_rede: DB,
    usuario_da_rede: Actor,
    canalPedido: Channel | None = None,
    status: Status | None = None,
    unidadeId: int | None = Query(default=None, gt=0),
    page: Page = 1,
    limit: Limit = 20,
):
    consulta_da_unidade = select(Order)
    if usuario_da_rede.cargo == Role.CLIENTE:
        consulta_da_unidade = consulta_da_unidade.where(Order.cliente_id == usuario_da_rede.id)
    elif usuario_da_rede.cargo != Role.ADMIN:
        consulta_da_unidade = consulta_da_unidade.where(Order.unidade_id == usuario_da_rede.unidade_id)
    if canalPedido:
        consulta_da_unidade = consulta_da_unidade.where(Order.canal == canalPedido)
    if status:
        consulta_da_unidade = consulta_da_unidade.where(Order.status == status)
    if unidadeId:
        consulta_da_unidade = consulta_da_unidade.where(Order.unidade_id == unidadeId)
    registros_da_pagina, existe_proxima_pagina = page_rows(
        sessao_da_rede, consulta_da_unidade.order_by(Order.id.desc()), page, limit
    )
    pagina_consultada = result_page(
        [present(pedido_listado) for pedido_listado in registros_da_pagina],
        page,
        limit,
        existe_proxima_pagina,
    )
    sessao_da_rede.commit()
    return pagina_consultada


@router.get(
    "/pedidos/{order_id}", response_model=OrderOut, tags=["Pedidos"], summary="Consultar um pedido"
)
def order_detail(order_id: int, sessao_da_rede: DB, usuario_da_rede: Actor, chamada_http: Request):
    pedido_em_atendimento = get_order(sessao_da_rede, order_id, usuario_da_rede)
    audit(
        sessao_da_rede,
        usuario_da_rede.id,
        pedido_em_atendimento.unidade_id,
        "PEDIDO_CONSULTADO",
        f"pedido:{pedido_em_atendimento.id}",
        chamada_http.state.request_id,
    )
    sessao_da_rede.commit()
    return present(pedido_em_atendimento)


@router.patch(
    "/pedidos/{order_id}/status",
    response_model=OrderOut,
    tags=["Pedidos"],
    summary="Atualizar status do pedido",
)
def order_status(
    order_id: int,
    etapa_recebida: StatusInput,
    sessao_da_rede: DB,
    usuario_da_rede: Actor,
    chamada_http: Request,
):
    return present(
        change_status(
            sessao_da_rede,
            usuario_da_rede,
            order_id,
            etapa_recebida.status,
            chamada_http.state.request_id,
        )
    )


def financial_view(pedido_em_atendimento, tentativa_financeira):
    return {
        "pedido": present(pedido_em_atendimento),
        "operacao": (
            None
            if not tentativa_financeira
            else {
                "referencia": tentativa_financeira.id,
                "tipo": tentativa_financeira.tipo,
                "resultado": tentativa_financeira.status,
                "motivo": tentativa_financeira.motivo,
            }
        ),
    }


@router.post(
    "/pedidos/{order_id}/pagamentos",
    response_model=FinancialOut,
    tags=["Pagamento mock"],
    summary="Simular pagamento",
    description="Cliente titular, atendente da unidade ou administrador. O pagamento é simulado e respeita a reserva e o estado do pedido.",
)
def pay(
    order_id: int,
    pagamento_recebido: PaymentInput,
    sessao_da_rede: DB,
    usuario_da_rede: Actor,
    chamada_http: Request,
):
    check_simulation(pagamento_recebido.resultado)
    return financial_view(
        *financial_operation(
            sessao_da_rede,
            usuario_da_rede,
            order_id,
            pagamento_recebido.resultado,
            "PAGAMENTO",
            chamada_http.state.request_id,
        )
    )


@router.post(
    "/pedidos/{order_id}/cancelamentos",
    response_model=FinancialOut,
    tags=["Pedidos"],
    summary="Cancelar pedido ou solicitar estorno administrativo",
    description="Antes do preparo, segue as permissões do pedido. Após o preparo ou a entrega, somente ADMIN pode solicitar estorno total, com motivo obrigatório. Não devolve produtos preparados ao estoque.",
)
def cancel(
    order_id: int,
    cancelamento_recebido: CancellationInput,
    sessao_da_rede: DB,
    usuario_da_rede: Actor,
    chamada_http: Request,
):
    check_simulation(cancelamento_recebido.resultado)
    return financial_view(
        *financial_operation(
            sessao_da_rede,
            usuario_da_rede,
            order_id,
            cancelamento_recebido.resultado,
            "ESTORNO",
            chamada_http.state.request_id,
            cancelamento_recebido.motivo,
        )
    )


@router.get(
    "/pedidos/{order_id}/pagamentos",
    response_model=PageOut[AttemptOut],
    tags=["Pagamento mock"],
    summary="Consultar tentativas de pagamento e estorno",
)
def attempts(
    order_id: int, sessao_da_rede: DB, usuario_da_rede: Actor, page: Page = 1, limit: Limit = 20
):
    get_order(sessao_da_rede, order_id, usuario_da_rede)
    registros_da_pagina, existe_proxima_pagina = page_rows(
        sessao_da_rede,
        select(PaymentAttempt)
        .where(PaymentAttempt.pedido_id == order_id)
        .order_by(PaymentAttempt.criado_em, PaymentAttempt.id),
        page,
        limit,
    )
    pagina_consultada = result_page(
        [
            {
                "referencia": registro_de_historico.id,
                "tipo": registro_de_historico.tipo,
                "resultado": registro_de_historico.status,
                "motivo": registro_de_historico.motivo,
                "criadoEm": registro_de_historico.criado_em,
            }
            for registro_de_historico in registros_da_pagina
        ],
        page,
        limit,
        existe_proxima_pagina,
    )
    sessao_da_rede.commit()
    return pagina_consultada


@router.get(
    "/auditoria",
    response_model=PageOut[AuditOut],
    tags=["Auditoria"],
    summary="Consultar histórico de ações",
)
def audit_list(
    sessao_da_rede: DB,
    usuario_da_rede: Actor,
    chamada_http: Request,
    page: Page = 1,
    limit: Limit = 20,
):
    require_role(usuario_da_rede, Role.GERENTE, Role.ADMIN)
    consulta_da_unidade = select(Audit)
    if usuario_da_rede.cargo != Role.ADMIN:
        consulta_da_unidade = consulta_da_unidade.where(Audit.unidade_id == usuario_da_rede.unidade_id)
    registros_da_pagina, existe_proxima_pagina = page_rows(
        sessao_da_rede, consulta_da_unidade.order_by(Audit.id.desc()), page, limit
    )
    pagina_consultada = result_page(
        [
            {
                "id": registro_de_historico.id,
                "atorId": registro_de_historico.responsavel_id,
                "unidadeId": registro_de_historico.unidade_id,
                "acao": registro_de_historico.acao,
                "recurso": registro_de_historico.recurso_alterado,
                "requestId": registro_de_historico.id_requisicao,
                "criadoEm": registro_de_historico.criado_em,
            }
            for registro_de_historico in registros_da_pagina
        ],
        page,
        limit,
        existe_proxima_pagina,
    )
    audit(
        sessao_da_rede,
        usuario_da_rede.id,
        usuario_da_rede.unidade_id,
        "AUDITORIA_CONSULTADA",
        "auditoria",
        chamada_http.state.request_id,
    )
    sessao_da_rede.commit()
    return pagina_consultada

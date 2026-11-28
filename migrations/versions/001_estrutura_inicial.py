"""Cra as tabelas da aplicação de pedidos."""

from alembic import op
import sqlalchemy as sa


revision = "001"
down_revision = None


def upgrade():
    op.create_table(
        "produtos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nome", sa.String(100), nullable=False),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "unidades",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nome", sa.String(100), nullable=False),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "estoques",
        sa.Column("unidade_id", sa.Integer(), nullable=False),
        sa.Column("produto_id", sa.Integer(), nullable=False),
        sa.Column("preco", sa.Numeric(12, 2), nullable=False),
        sa.Column("quantidade", sa.Integer(), nullable=False),
        sa.Column("reserva", sa.Integer(), nullable=False),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.CheckConstraint("preco > 0"),
        sa.CheckConstraint("quantidade >= 0 AND reserva >= 0 AND reserva <= quantidade"),
        sa.ForeignKeyConstraint(["produto_id"], ["produtos.id"]),
        sa.ForeignKeyConstraint(["unidade_id"], ["unidades.id"]),
        sa.PrimaryKeyConstraint("unidade_id", "produto_id"),
    )
    op.create_table(
        "usuarios",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nome", sa.String(100), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("senha_hash", sa.String(255), nullable=False),
        sa.Column("cargo", sa.String(20), nullable=False),
        sa.Column("unidade_id", sa.Integer(), nullable=True),
        sa.Column("ativo", sa.Boolean(), nullable=False),
        sa.CheckConstraint("cargo IN ('CLIENTE','ADMIN') OR unidade_id IS NOT NULL"),
        sa.CheckConstraint("cargo IN ('CLIENTE','ATENDENTE','COZINHA','GERENTE','ADMIN')"),
        sa.ForeignKeyConstraint(["unidade_id"], ["unidades.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_table(
        "auditoria",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("responsavel_id", sa.Integer(), nullable=True),
        sa.Column("unidade_id", sa.Integer(), nullable=True),
        sa.Column("acao", sa.String(60), nullable=False),
        sa.Column("recurso_alterado", sa.String(80), nullable=False),
        sa.Column("id_requisicao", sa.String(36), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["responsavel_id"], ["usuarios.id"]),
        sa.ForeignKeyConstraint(["unidade_id"], ["unidades.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_auditoria_unidade_id", "auditoria", ["unidade_id", "id"])
    op.create_table(
        "pedidos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("unidade_id", sa.Integer(), nullable=False),
        sa.Column("cliente_id", sa.Integer(), nullable=False),
        sa.Column("responsavel_id", sa.Integer(), nullable=False),
        sa.Column("canal", sa.String(10), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("total", sa.Numeric(12, 2), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("operation_id", sa.String(36), nullable=True),
        sa.Column("expira_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("canal IN ('APP','TOTEM','BALCAO','PICKUP','WEB')"),
        sa.CheckConstraint(
            "status IN ('AGUARDANDO_PAGAMENTO','RECEBIDO','EM_PREPARO','PRONTO','ENTREGUE','CANCELADO')"
        ),
        sa.CheckConstraint("total > 0"),
        sa.ForeignKeyConstraint(["responsavel_id"], ["usuarios.id"]),
        sa.ForeignKeyConstraint(["cliente_id"], ["usuarios.id"]),
        sa.ForeignKeyConstraint(["unidade_id"], ["unidades.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("responsavel_id", "idempotency_key"),
    )
    op.create_index("ix_pedidos_canal_data", "pedidos", ["canal", "criado_em"])
    op.create_index("ix_pedidos_cliente_data", "pedidos", ["cliente_id", "criado_em"])
    op.create_index("ix_pedidos_expiracao", "pedidos", ["status", "expira_em"])
    op.create_index(
        "ix_pedidos_unidade_status_data", "pedidos", ["unidade_id", "status", "criado_em"]
    )
    op.create_table(
        "itens_pedido",
        sa.Column("pedido_id", sa.Integer(), nullable=False),
        sa.Column("produto_id", sa.Integer(), nullable=False),
        sa.Column("quantidade", sa.Integer(), nullable=False),
        sa.Column("preco_unitario", sa.Numeric(12, 2), nullable=False),
        sa.CheckConstraint("quantidade > 0 AND preco_unitario > 0"),
        sa.ForeignKeyConstraint(["pedido_id"], ["pedidos.id"]),
        sa.ForeignKeyConstraint(["produto_id"], ["produtos.id"]),
        sa.PrimaryKeyConstraint("pedido_id", "produto_id"),
    )
    op.create_table(
        "movimentacoes_estoque",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("unidade_id", sa.Integer(), nullable=False),
        sa.Column("produto_id", sa.Integer(), nullable=False),
        sa.Column("pedido_id", sa.Integer(), nullable=True),
        sa.Column("responsavel_id", sa.Integer(), nullable=True),
        sa.Column("quantidade_movimentada", sa.Integer(), nullable=False),
        sa.Column("saldo_posmovimentacao", sa.Integer(), nullable=False),
        sa.Column("motivo", sa.String(120), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["responsavel_id"], ["usuarios.id"]),
        sa.ForeignKeyConstraint(["pedido_id"], ["pedidos.id"]),
        sa.ForeignKeyConstraint(["produto_id"], ["produtos.id"]),
        sa.ForeignKeyConstraint(["unidade_id"], ["unidades.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_movimentos_unidade_produto", "movimentacoes_estoque", ["unidade_id", "produto_id", "id"]
    )
    op.create_table(
        "tentativas_pagamento",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("pedido_id", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(15), nullable=False),
        sa.Column("status", sa.String(15), nullable=False),
        sa.Column("resultado_esperado", sa.String(15), nullable=False),
        sa.Column("motivo", sa.String(240), nullable=True),
        sa.Column("responsavel_id", sa.Integer(), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("tipo IN ('PAGAMENTO','ESTORNO')"),
        sa.CheckConstraint("status IN ('PROCESSANDO','APROVADO','RECUSADO','INDISPONIVEL')"),
        sa.ForeignKeyConstraint(["responsavel_id"], ["usuarios.id"]),
        sa.ForeignKeyConstraint(["pedido_id"], ["pedidos.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tentativas_pedido", "tentativas_pagamento", ["pedido_id", "criado_em"])
    op.create_index(
        "uq_estorno_aprovado",
        "tentativas_pagamento",
        ["pedido_id"],
        unique=True,
        postgresql_where=sa.text("tipo = 'ESTORNO' AND status = 'APROVADO'"),
    )
    op.create_index(
        "uq_pagamento_aprovado",
        "tentativas_pagamento",
        ["pedido_id"],
        unique=True,
        postgresql_where=sa.text("tipo = 'PAGAMENTO' AND status = 'APROVADO'"),
    )


def downgrade():
    op.drop_table("tentativas_pagamento")
    op.drop_table("movimentacoes_estoque")
    op.drop_table("itens_pedido")
    op.drop_table("pedidos")
    op.drop_table("auditoria")
    op.drop_table("usuarios")
    op.drop_table("estoques")
    op.drop_table("unidades")
    op.drop_table("produtos")

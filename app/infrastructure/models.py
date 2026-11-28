from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Unit(Base):
    __tablename__ = "unidades"
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(100))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)


class User(Base):
    __tablename__ = "usuarios"
    __table_args__ = (
        CheckConstraint("cargo IN ('CLIENTE','ATENDENTE','COZINHA','GERENTE','ADMIN')"),
        CheckConstraint("cargo IN ('CLIENTE','ADMIN') OR unidade_id IS NOT NULL"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    senha_hash: Mapped[str] = mapped_column(String(255))
    cargo: Mapped[str] = mapped_column(String(20), default="CLIENTE")
    unidade_id: Mapped[int | None] = mapped_column(ForeignKey("unidades.id"))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)


class Product(Base):
    __tablename__ = "produtos"
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(100))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)


class Stock(Base):
    __tablename__ = "estoques"
    __table_args__ = (
        CheckConstraint("quantidade >= 0 AND reserva >= 0 AND reserva <= quantidade"),
        CheckConstraint("preco > 0"),
    )
    unidade_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"), primary_key=True)
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"), primary_key=True)
    preco: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    quantidade: Mapped[int] = mapped_column(Integer, default=0)
    reserva: Mapped[int] = mapped_column(Integer, default=0)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)


class Order(Base):
    __tablename__ = "pedidos"
    __table_args__ = (
        UniqueConstraint("responsavel_id", "idempotency_key"),
        CheckConstraint("total > 0"),
        CheckConstraint("canal IN ('APP','TOTEM','BALCAO','PICKUP','WEB')"),
        CheckConstraint(
            "status IN ('AGUARDANDO_PAGAMENTO','RECEBIDO','EM_PREPARO','PRONTO','ENTREGUE','CANCELADO')"
        ),
        Index("ix_pedidos_unidade_status_data", "unidade_id", "status", "criado_em"),
        Index("ix_pedidos_cliente_data", "cliente_id", "criado_em"),
        Index("ix_pedidos_canal_data", "canal", "criado_em"),
        Index("ix_pedidos_expiracao", "status", "expira_em"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    unidade_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"))
    cliente_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    responsavel_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    canal: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(30), default="AGUARDANDO_PAGAMENTO")
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    idempotency_key: Mapped[str] = mapped_column(String(100))
    fingerprint: Mapped[str] = mapped_column(String(64))
    operation_id: Mapped[str | None] = mapped_column(String(36))
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    items: Mapped[list["OrderItem"]] = relationship(lazy="selectin", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "itens_pedido"
    __table_args__ = (CheckConstraint("quantidade > 0 AND preco_unitario > 0"),)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos.id"), primary_key=True)
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"), primary_key=True)
    quantidade: Mapped[int] = mapped_column(Integer)
    preco_unitario: Mapped[Decimal] = mapped_column(Numeric(12, 2))


class PaymentAttempt(Base):
    __tablename__ = "tentativas_pagamento"
    __table_args__ = (
        CheckConstraint("tipo IN ('PAGAMENTO','ESTORNO')"),
        CheckConstraint("status IN ('PROCESSANDO','APROVADO','RECUSADO','INDISPONIVEL')"),
        Index("ix_tentativas_pedido", "pedido_id", "criado_em"),
        Index(
            "uq_pagamento_aprovado",
            "pedido_id",
            unique=True,
            postgresql_where=text("tipo = 'PAGAMENTO' AND status = 'APROVADO'"),
        ),
        Index(
            "uq_estorno_aprovado",
            "pedido_id",
            unique=True,
            postgresql_where=text("tipo = 'ESTORNO' AND status = 'APROVADO'"),
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos.id"))
    tipo: Mapped[str] = mapped_column(String(15))
    status: Mapped[str] = mapped_column(String(15), default="PROCESSANDO")
    resultado_esperado: Mapped[str] = mapped_column(String(15))
    motivo: Mapped[str | None] = mapped_column(String(240))
    responsavel_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StockMovement(Base):
    __tablename__ = "movimentacoes_estoque"
    __table_args__ = (Index("ix_movimentos_unidade_produto", "unidade_id", "produto_id", "id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    unidade_id: Mapped[int] = mapped_column(ForeignKey("unidades.id"))
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"))
    pedido_id: Mapped[int | None] = mapped_column(ForeignKey("pedidos.id"))
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    quantidade_movimentada: Mapped[int] = mapped_column(Integer)
    saldo_posmovimentacao: Mapped[int] = mapped_column(Integer)
    motivo: Mapped[str] = mapped_column(String(120))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Audit(Base):
    __tablename__ = "auditoria"
    __table_args__ = (Index("ix_auditoria_unidade_id", "unidade_id", "id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    unidade_id: Mapped[int | None] = mapped_column(ForeignKey("unidades.id"))
    acao: Mapped[str] = mapped_column(String(60))
    recurso_alterado: Mapped[str] = mapped_column(String(80))
    id_requisicao: Mapped[str] = mapped_column(String(36))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

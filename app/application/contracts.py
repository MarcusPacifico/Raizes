from datetime import datetime
from decimal import Decimal
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.domain.rules import Channel, Outcome, Status


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Register(Input):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"nome": "Ana", "email": "ana@example.com", "senha": "SenhaExemplo123!"}]
        }
    )
    nome: str = Field(min_length=2, max_length=100)
    email: EmailStr
    senha: str = Field(min_length=10, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, email_informado):
        return str(email_informado).lower()


class Login(Input):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"email": "cliente@demo.example.com", "senha": "informe-a-senha-do-seed"}]
        }
    )
    email: EmailStr
    senha: str = Field(min_length=1, max_length=128)


class ItemInput(Input):
    produtoId: int = Field(gt=0, strict=True)
    quantidade: int = Field(gt=0, le=100, strict=True)


class OrderInput(Input):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"unidadeId": 1, "canalPedido": "APP", "itens": [{"produtoId": 1, "quantidade": 2}]}
            ]
        }
    )
    unidadeId: int = Field(gt=0, strict=True)
    canalPedido: Channel
    clienteId: int | None = Field(default=None, gt=0, strict=True)
    itens: list[ItemInput] = Field(min_length=1, max_length=50)


class StatusInput(Input):
    status: Status


class PaymentInput(Input):
    resultado: Outcome = Outcome.APROVADO


class CancellationInput(PaymentInput):
    motivo: str | None = Field(default=None, min_length=5, max_length=240)


class MovementInput(Input):
    quantidade: int = Field(strict=True, ge=-100000, le=100000)
    motivo: str = Field(min_length=5, max_length=120)

    @field_validator("quantidade")
    @classmethod
    def nonzero(cls, quantidade_informada):
        if quantidade_informada == 0:
            raise ValueError("Informe uma quantidade diferente de zero.")
        return quantidade_informada


class NameInput(Input):
    nome: str = Field(min_length=2, max_length=100)


class OfferInput(Input):
    preco: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    ativo: bool = True


class ErrorResponse(BaseModel):
    error: str
    message: str
    details: list[dict] = Field(default_factory=list)
    timestamp: str
    path: str
    requestId: str


class UserOut(BaseModel):
    id: int
    nome: str
    perfil: str
    unidadeId: int | None


class TokenOut(BaseModel):
    accessToken: str
    tokenType: str
    expiresIn: int
    user: UserOut


class UnitOut(BaseModel):
    id: int
    nome: str


class MenuOut(BaseModel):
    produtoId: int
    nome: str
    preco: str
    disponivel: int


class StockOut(BaseModel):
    produtoId: int
    saldo: int
    reservado: int
    disponivel: int | None = None


class OfferOut(BaseModel):
    produtoId: int
    unidadeId: int
    preco: str
    ativo: bool


class ItemOut(BaseModel):
    produtoId: int
    quantidade: int
    precoUnitario: str


class OrderOut(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": 1,
                    "unidadeId": 1,
                    "clienteId": 1,
                    "canalPedido": "APP",
                    "status": "AGUARDANDO_PAGAMENTO",
                    "total": "24.00",
                    "expiraEm": "2026-11-08T15:15:00Z",
                    "criadoEm": "2026-11-08T15:00:00Z",
                    "itens": [{"produtoId": 1, "quantidade": 2, "precoUnitario": "12.00"}],
                }
            ]
        }
    )
    id: int
    unidadeId: int
    clienteId: int
    canalPedido: Channel
    status: Status
    total: str
    expiraEm: datetime
    criadoEm: datetime
    itens: list[ItemOut]


class OperationOut(BaseModel):
    referencia: str
    tipo: str
    resultado: str
    motivo: str | None = None


class FinancialOut(BaseModel):
    pedido: OrderOut
    operacao: OperationOut | None


class AttemptOut(OperationOut):
    criadoEm: datetime


class AuditOut(BaseModel):
    id: int
    atorId: int | None
    unidadeId: int | None
    acao: str
    recurso: str
    requestId: str
    criadoEm: datetime


T = TypeVar("T")


class PageOut(BaseModel, Generic[T]):
    items: list[T]
    page: int
    limit: int
    hasMore: bool

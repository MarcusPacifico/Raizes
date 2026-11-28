import argparse
import os
import time
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select

from app.application.orders import expire_reservations, finalize_attempt
from app.infrastructure.config import settings
from app.infrastructure.database import SessionLocal
from app.infrastructure.gateway import MockGateway
from app.infrastructure.models import PaymentAttempt, Product, Stock, Unit, User
from app.infrastructure.security import password_hash


def seed(total_clientes_carga=0):
    if settings().environment != "development":
        raise SystemExit("Dados demonstrativos só são permitidos em development.")
    senha_demonstracao = os.environ.get("DEMO_PASSWORD")
    if not senha_demonstracao or len(senha_demonstracao) < 10:
        raise SystemExit("Defina DEMO_PASSWORD com pelo menos 10 caracteres.")
    senha_preparada = password_hash.hash(senha_demonstracao)
    with SessionLocal() as sessao_da_rede:
        if not sessao_da_rede.scalar(select(Unit.id).limit(1)):
            unidades_da_rede = [Unit(nome="Centro"), Unit(nome="Boa Vista")]
            produtos_iniciais = [
                Product(nome="Tapioca de queijo"),
                Product(nome="Cuscuz com ovo"),
                Product(nome="Suco de cajá"),
            ]
            sessao_da_rede.add_all(unidades_da_rede + produtos_iniciais)
            sessao_da_rede.flush()
            for unidade_preparada in unidades_da_rede:
                for produto_preparado, preco_inicial in zip(
                    produtos_iniciais, ["12.00", "15.00", "8.00"]
                ):
                    sessao_da_rede.add(
                        Stock(
                            unidade_id=unidade_preparada.id,
                            produto_id=produto_preparado.id,
                            preco=Decimal(preco_inicial),
                            quantidade=10000,
                            reserva=0,
                        )
                    )
        id_unidade_inicial = sessao_da_rede.scalar(select(Unit.id).order_by(Unit.id))
        for perfil_demonstracao in ["CLIENTE", "ATENDENTE", "COZINHA", "GERENTE", "ADMIN"]:
            email_demonstracao = f"{perfil_demonstracao.lower()}@demo.example.com"
            if not sessao_da_rede.scalar(select(User.id).where(User.email == email_demonstracao)):
                sessao_da_rede.add(
                    User(
                        nome=perfil_demonstracao.title(),
                        email=email_demonstracao,
                        senha_hash=senha_preparada,
                        cargo=perfil_demonstracao,
                        unidade_id=(
                            None
                            if perfil_demonstracao in ["CLIENTE", "ADMIN"]
                            else id_unidade_inicial
                        ),
                    )
                )
        # Reaproveita o hash só nas contas fictícias; o cadastro normal gera um novo para cada senha.
        for numero_cliente_carga in range(1, total_clientes_carga + 1):
            email_demonstracao = f"carga{numero_cliente_carga}@demo.example.com"
            if not sessao_da_rede.scalar(select(User.id).where(User.email == email_demonstracao)):
                sessao_da_rede.add(
                    User(
                        nome=f"Cliente carga {numero_cliente_carga}",
                        email=email_demonstracao,
                        senha_hash=senha_preparada,
                        cargo="CLIENTE",
                    )
                )
        sessao_da_rede.commit()
    print("Dados demonstrativos preparados; nenhuma senha exibida.")


def reconcile():
    if settings().environment != "development":
        raise SystemExit("Conciliação disponível apenas para o simulador.")
    with SessionLocal() as sessao_da_rede:
        tentativas_pendentes = list(
            sessao_da_rede.scalars(
                select(PaymentAttempt).where(PaymentAttempt.status == "PROCESSANDO")
            )
        )
        referencias_pendentes = [
            (tentativa_pendente.id, tentativa_pendente.resultado_esperado)
            for tentativa_pendente in tentativas_pendentes
        ]
        sessao_da_rede.rollback()
        for referencia_financeira, resultado_esperado in referencias_pendentes:
            resultado_retomado = MockGateway().execute(referencia_financeira, resultado_esperado)
            finalize_attempt(
                sessao_da_rede, referencia_financeira, resultado_retomado, str(uuid4())
            )
    print(f"Conciliação mock concluída: {len(referencias_pendentes)} operações verificadas.")


def main():
    comandos_da_rede = argparse.ArgumentParser(description="Operações locais da API")
    comandos_da_rede.add_argument("command", choices=["seed", "expire", "expire-loop", "reconcile"])
    comandos_da_rede.add_argument(
        "--load-users", type=int, default=0, choices=range(0, 251), metavar="0..250"
    )
    opcoes_da_rede = comandos_da_rede.parse_args()
    if opcoes_da_rede.command == "seed":
        seed(opcoes_da_rede.load_users)
    elif opcoes_da_rede.command == "reconcile":
        reconcile()
    else:
        while True:
            with SessionLocal() as sessao_da_rede:
                reservas_liberadas = expire_reservations(sessao_da_rede)
            print(f"Reservas expiradas: {reservas_liberadas}")
            if opcoes_da_rede.command == "expire":
                break
            time.sleep(10)


if __name__ == "__main__":
    main()

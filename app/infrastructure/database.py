from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.infrastructure.config import settings


class Base(DeclarativeBase):
    pass


configuracao_do_banco = settings()
engine = create_engine(
    configuracao_do_banco.database_url.get_secret_value(),
    pool_size=configuracao_do_banco.pool_size,
    max_overflow=configuracao_do_banco.pool_overflow,
    pool_timeout=configuracao_do_banco.pool_timeout,
    pool_pre_ping=True,
    connect_args={
        "connect_timeout": 3,
        "options": "-c statement_timeout=3000 -c lock_timeout=1500",
    },
)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_session():
    with SessionLocal() as sessao_da_rede:
        try:
            yield sessao_da_rede
        except Exception:
            sessao_da_rede.rollback()
            raise

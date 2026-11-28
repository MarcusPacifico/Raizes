from datetime import timedelta

import jwt
from pwdlib import PasswordHash

from app.infrastructure.config import settings
from app.infrastructure.models import utcnow

password_hash = PasswordHash.recommended()
DUMMY_HASH = password_hash.hash("credencial-ficticia-nao-utilizada")


def issue_token(id_da_conta: int):
    configuracao_do_acesso = settings()
    momento_do_login = utcnow()
    return jwt.encode(
        {
            "sub": str(id_da_conta),
            "iat": momento_do_login,
            "exp": momento_do_login + timedelta(minutes=configuracao_do_acesso.token_minutes),
            "iss": "raizes-api",
            "aud": "raizes-client",
        },
        configuracao_do_acesso.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


def decode_token(token_da_conta: str):
    return int(
        jwt.decode(
            token_da_conta,
            settings().jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer="raizes-api",
            audience="raizes-client",
            options={"require": ["sub", "iat", "exp", "iss", "aud"]},
        )["sub"]
    )

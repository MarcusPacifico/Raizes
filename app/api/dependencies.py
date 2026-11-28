from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.domain.rules import BusinessError, Role
from app.infrastructure.database import get_session
from app.infrastructure.models import Order, User
from app.infrastructure.security import decode_token

DB = Annotated[Session, Depends(get_session)]
bearer = HTTPBearer(auto_error=False)


def current_user(
    sessao_da_rede: DB,
    credencial_recebida: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    if not credencial_recebida:
        raise BusinessError("NAO_AUTENTICADO", "Informe um token válido.", 401)
    try:
        conta_autenticada = sessao_da_rede.get(User, decode_token(credencial_recebida.credentials))
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise BusinessError("NAO_AUTENTICADO", "Token inválido ou expirado.", 401)
    if not conta_autenticada or not conta_autenticada.ativo:
        raise BusinessError("NAO_AUTENTICADO", "Usuário indisponível.", 401)
    # Libera a conexão depois de conferir o usuário. Sem isso, muitas chamadas
    # podem ficar esperando uma conexão antes de chegar à rota.
    sessao_da_rede.commit()
    return conta_autenticada


Actor = Annotated[User, Depends(current_user)]

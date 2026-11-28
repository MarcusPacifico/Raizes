from app.domain.rules import BusinessError, Role
from app.infrastructure.models import Order, User


def require_role(conta_responsavel: User, *perfis_permitidos: Role):
    if conta_responsavel.cargo not in perfis_permitidos:
        raise BusinessError("SEM_PERMISSAO", "Seu perfil não permite esta operação.", 403)


def check_unit(conta_responsavel: User, id_unidade_solicitada: int):
    if conta_responsavel.cargo != Role.ADMIN and conta_responsavel.unidade_id != id_unidade_solicitada:
        raise BusinessError("SEM_PERMISSAO", "A unidade está fora do seu acesso.", 403)


def check_order(conta_responsavel: User, pedido_consultado: Order):
    if conta_responsavel.cargo == Role.CLIENTE:
        if pedido_consultado.cliente_id != conta_responsavel.id:
            raise BusinessError("NAO_ENCONTRADO", "Pedido não encontrado.", 404)
    else:
        check_unit(conta_responsavel, pedido_consultado.unidade_id)

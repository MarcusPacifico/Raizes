from enum import StrEnum


class Role(StrEnum):
    CLIENTE = "CLIENTE"
    ATENDENTE = "ATENDENTE"
    COZINHA = "COZINHA"
    GERENTE = "GERENTE"
    ADMIN = "ADMIN"


class Channel(StrEnum):
    APP = "APP"
    TOTEM = "TOTEM"
    BALCAO = "BALCAO"
    PICKUP = "PICKUP"
    WEB = "WEB"


class Status(StrEnum):
    AGUARDANDO_PAGAMENTO = "AGUARDANDO_PAGAMENTO"
    RECEBIDO = "RECEBIDO"
    EM_PREPARO = "EM_PREPARO"
    PRONTO = "PRONTO"
    ENTREGUE = "ENTREGUE"
    CANCELADO = "CANCELADO"


class Outcome(StrEnum):
    APROVADO = "APROVADO"
    RECUSADO = "RECUSADO"
    INDISPONIVEL = "INDISPONIVEL"


class BusinessError(Exception):
    def __init__(self, codigo_da_regra: str, mensagem_da_regra: str, codigo_http: int = 409):
        self.code, self.message, self.status = codigo_da_regra, mensagem_da_regra, codigo_http


def validate_transition(etapa_atual: str, proxima_etapa: Status, perfil_responsavel: str):
    transicoes_por_perfil = {
        (Status.RECEBIDO, Status.EM_PREPARO): {Role.COZINHA, Role.GERENTE, Role.ADMIN},
        (Status.EM_PREPARO, Status.PRONTO): {Role.COZINHA, Role.GERENTE, Role.ADMIN},
        (Status.PRONTO, Status.ENTREGUE): {Role.ATENDENTE, Role.GERENTE, Role.ADMIN},
    }
    perfis_da_etapa = transicoes_por_perfil.get((etapa_atual, proxima_etapa))
    if not perfis_da_etapa:
        raise BusinessError("TRANSICAO_INVALIDA", "Essa mudança de status não é permitida.")
    if perfil_responsavel not in perfis_da_etapa:
        raise BusinessError("SEM_PERMISSAO", "Seu perfil não pode realizar essa etapa.", 403)

import time
from typing import Protocol

from app.domain.rules import Outcome
from app.infrastructure.config import settings


class PaymentGateway(Protocol):
    def execute(self, referencia_da_tentativa: str, resultado_simulado: Outcome) -> Outcome: ...


class MockGateway:
    """Simula a espera e a resposta do pagamento, sem movimentar dinheiro."""

    def execute(self, referencia_da_tentativa: str, resultado_simulado: Outcome) -> Outcome:
        configuracao_do_simulador = settings()
        time.sleep(
            min(
                configuracao_do_simulador.mock_latency_ms,
                configuracao_do_simulador.payment_timeout_ms,
            )
            / 1000
        )
        if configuracao_do_simulador.mock_latency_ms > configuracao_do_simulador.payment_timeout_ms:
            return Outcome.INDISPONIVEL
        return resultado_simulado

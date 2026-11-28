"""Simula compras durante o pico de almoço no banco demonstrativo."""

import itertools
import logging
import os
import random
from uuid import uuid4

import gevent
from locust import HttpUser, LoadTestShape, between, events, task
from locust.exception import StopUser

numeracao_clientes = itertools.count(1)


@events.test_start.add_listener
def iniciar_contagem(environment, **kwargs):
    global numeracao_clientes
    numeracao_clientes = itertools.count(1)


def conferir_resposta(resposta, codigo_esperado):
    if resposta.status_code != codigo_esperado:
        resposta.failure(f"Esperado HTTP {codigo_esperado}; recebido {resposta.status_code}.")
        return None
    try:
        return resposta.json()
    except ValueError:
        resposta.failure("A resposta não contém JSON válido.")
        return None


class ClienteAlmoco(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        numero_cliente = next(numeracao_clientes)
        senha_demonstracao = os.environ.get("DEMO_PASSWORD")
        if not senha_demonstracao or numero_cliente > 250:
            logging.error("Prepare as 250 contas de carga e configure DEMO_PASSWORD.")
            raise StopUser()
        with self.client.post(
            "/api/auth/login",
            json={"email": f"carga{numero_cliente}@demo.example.com", "senha": senha_demonstracao},
            name="00 Login",
            catch_response=True,
            timeout=30,
        ) as resposta:
            dados = conferir_resposta(resposta, 200)
            if not dados or not dados.get("accessToken"):
                resposta.failure("Login não retornou um token válido.")
                raise StopUser()
            self.cabecalhos = {"Authorization": "Bearer " + dados["accessToken"]}
        self.unidade = random.choice([1, 2])
        self.canal = random.choice(["APP", "TOTEM", "WEB", "PICKUP"])

    @task
    def comprar(self):
        with self.client.get(
            f"/api/unidades/{self.unidade}/cardapio",
            name="01 Cardápio",
            catch_response=True,
            timeout=30,
        ) as resposta:
            dados = conferir_resposta(resposta, 200)
            if dados is None:
                return
            produtos = [item for item in dados.get("items", []) if item.get("disponivel", 0) > 0]
            if not produtos:
                resposta.failure("Sem produto disponível para continuar a compra.")
                return
        gevent.sleep(random.uniform(1, 3))
        with self.client.post(
            "/api/pedidos",
            headers={**self.cabecalhos, "Idempotency-Key": str(uuid4())},
            json={
                "unidadeId": self.unidade,
                "canalPedido": self.canal,
                "itens": [{"produtoId": random.choice(produtos)["produtoId"], "quantidade": 1}],
            },
            name="02 Criar pedido",
            catch_response=True,
            timeout=30,
        ) as resposta:
            dados = conferir_resposta(resposta, 201)
            if dados is None:
                return
            if not dados.get("id") or dados.get("status") != "AGUARDANDO_PAGAMENTO":
                resposta.failure("Pedido criado sem identificador ou com status inesperado.")
                return
            pedido = dados["id"]
        gevent.sleep(random.uniform(1, 3))
        with self.client.post(
            f"/api/pedidos/{pedido}/pagamentos",
            headers=self.cabecalhos,
            json={"resultado": "APROVADO"},
            name="03 Pagamento",
            catch_response=True,
            timeout=30,
        ) as resposta:
            dados = conferir_resposta(resposta, 200)
            if dados is None:
                return
            if (
                dados.get("operacao", {}).get("resultado") != "APROVADO"
                or dados.get("pedido", {}).get("status") != "RECEBIDO"
                or dados.get("pedido", {}).get("id") != pedido
            ):
                resposta.failure("Pagamento não confirmou aprovação e liberação do pedido.")
                return
        gevent.sleep(random.uniform(1, 3))
        with self.client.get(
            f"/api/pedidos/{pedido}",
            headers=self.cabecalhos,
            name="04 Acompanhar pedido",
            catch_response=True,
            timeout=30,
        ) as resposta:
            dados = conferir_resposta(resposta, 200)
            if dados is not None and (dados.get("id") != pedido or dados.get("status") != "RECEBIDO"):
                resposta.failure("Consulta não confirmou o pedido pago.")


class PicoAlmoco(LoadTestShape):
    etapas_pico = [(5, 60, 5), (250, 600, 5), (5, 120, 100)]

    def reset_time(self):
        super().reset_time()
        self.etapa = 0
        self.inicio_patamar = None
        self.inicio_subida = 0

    def tick(self):
        etapas = self.etapas_pico
        perfil = os.environ.get("LOAD_PROFILE", "pico")
        if perfil == "verificacao":
            etapas = [(5, 15, 5)]
        elif perfil != "pico":
            raise ValueError("LOAD_PROFILE deve ser pico ou verificacao.")
        if self.etapa >= len(etapas):
            return None
        alvo, duracao, ritmo = etapas[self.etapa]
        agora = self.get_run_time()
        if self.get_current_user_count() != alvo:
            self.inicio_patamar = None
            if agora - self.inicio_subida > 120:
                logging.error("Não foi possível atingir o patamar de %s usuários em 120 s.", alvo)
                self.runner.environment.process_exit_code = 1
                return None
            return alvo, ritmo
        if self.inicio_patamar is None:
            self.inicio_patamar = agora
            logging.info("Iniciando patamar de %s usuários por %s segundos.", alvo, duracao)
        if agora - self.inicio_patamar >= duracao:
            self.etapa += 1
            self.inicio_patamar = None
            self.inicio_subida = agora
            if self.etapa >= len(etapas):
                return None
            return etapas[self.etapa][0], etapas[self.etapa][2]
        return alvo, ritmo

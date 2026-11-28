# Pedidos da rede Raízes do Nordeste

Desenvolvi uma API para organizar os pedidos da Raízes do Nordeste por unidade e canal de atendimento. A aplicação consulta o cardápio, reserva os produtos, registra o pagamento mock e acompanha o pedido até a entrega.

Usei Python com FastAPI, PostgreSQL e Docker. Neste README, apresento a preparação do ambiente, as operações da API e os passos para reproduzir os testes.

## Como organizei a solução

Escolhi Python com FastAPI para implementar as operações de compra e validar os dados antes de registrar um pedido. Uso o Swagger para consultar e demonstrar essas operações. Para guardar os dados, escolhi PostgreSQL, pois preciso manter a relação entre unidade, produto, estoque e pedido, além de confirmar ou desfazer alterações em conjunto. Uso SQLAlchemy para acessar as tabelas e Alembic para acompanhar as mudanças na estrutura do banco.

Separei o saldo físico das reservas para lidar com clientes comprando ao mesmo tempo. Um produto pode continuar no estoque, mas já estar reservado para outra compra. Por isso, desconto as reservas ao calcular o que a unidade ainda pode vender. Também faço a criação do pedido e a reserva de todos os itens juntas: se faltar um produto, a operação inteira é cancelada, evitando registrar uma compra incompleta.

Adotei 15 minutos como prazo de reserva para liberar produtos de compras que não foram concluídas. Defini esse prazo como uma escolha da solução, que posso ajustar conforme a operação da Raízes do Nordeste. No atendimento comum, permito o cancelamento antes do preparo. Para resolver ocorrências após essa etapa, acrescentei o estorno total pelo administrador, com justificativa e sem devolver os produtos preparados ao estoque.

No Docker Compose, esta separado o banco, a aplicação, a rotina que libera reservas vencidas e o backup automático. Com essa organização, preparo os componentes necessários ao atendimento sm instalar Python e PostgreSQL individualmente no computador de destino. Reuni os serviços em uma configuração comum para facilitar a implntação e a manutenção da solução na Raízes do Nordeste.

No Dockerfile, reuni Python, bibliotecas e código na imagem da aplicação. No Compose, uso essa imagem para a API e para a rotina que libera reservas vencidas. Mantive o PostgreSQL em outro contêiner e configurei o volume `postgres_data` para preservar os dados ao encerrar os serviços.

Registrei as bibliotecas e suas versões principais em `pyproject.toml`, que uso na construção da imagem Docker.

## Estrutura das pastas

Organizei as principais pastas da seguinte forma:

```text
raizes-do-nordeste/
├── app/
│   ├── api/              Rotas e autenticação das chamadas
│   ├── application/      Operações dos pedidos e permissões
│   ├── domain/           Cargos, canais e regras de status
│   └── infrastructure/   Banco de dados, senhas e gateway mock
├── carga/                Jornada de compras simulada no Locust
├── docs/
│   ├── diagramas/        Fontes e imagens dos diagramas
│   ├── evidencias/
│   │   ├── postman/      Prints das requisições
│   │   ├── swagger/      Prints da documentação da API
│   │   └── carga/        Print e JSON da rajada de 250 pedidos
│   └── openapi/          Contrato da API
├── migrations/           Alterações da estrutura do banco
├── postman/              Coleção com as 15 requisições
└── scripts/              Inicialização, backup, rajada e conferência dos dados
```

Durante a execução, o backup grava as cópias em `backups/`, e os novos testes de carga salvam os resultados em `carga/resultados/`.

## Executar com Docker

Preparei a execução com Docker Desktop, contêineres Linux e Docker Compose. O projeto tem o nome fixo `raizes-do-nordeste`, independentemente da pasta usada. Todas as chamadas da API usam a mesma porta; o caminho, como `/api/pedidos`, indica a operação. Para iniciar, execute os comandos abaixo no PowerShell, na raiz do projeto.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/configurar_docker.ps1
docker compose --env-file .env.docker up --build -d --wait
```

Preparei o primeiro comando para criar `.env.docker` com `raizes123` para o banco e `Raizes1234` para os usuários fictícios. Escolhi valores fáceis de consultar nos testes locais e mantive um exemplo das variáveis em `.env.example`. Se `.env.docker` já existir, o script preserva os valores salvos. Uso essas credenciais apenas na demonstração local.

Com o segundo comando, construo a imagem e inicio os serviços. Na primeira execução, é necessário baixar as imagens e as bibliotecas. Configurei a API para preparar as tabelas e os dados de demonstração antes de atender chamadas.

Para demonstrar o funcionamento, preparei um cardápio com tapioca de queijo, cuscuz com ovo e suco de cajá, usando preços fictícios. Para a simulação de carga, defini um saldo inicial de 10.000 unidades de cada produto por unidade, evitando que a falta de estoque interrompesse o ensaio. Esses cadastros são preparados pela função `seed`, em `app/cli.py`, quando o banco está vazio.

Na execução, `db` mantém o PostgreSQL e `api` inicia o atendimento das chamadas. A rotina `expiracao` verifica reservas vencidas a cada dez segundos, enquanto `backup` cuida das cópias do banco. O serviço `carga` executa o Locust ou o script da rajada somente quando solicitado.

Defini uma ordem de início para evitar consultas antes de as tabelas estarem prontas: a API aguarda o banco responder e a rotina de expiração aguarda a API ficar disponível. Uso `db:5432` como endereço do banco dentro da rede do Docker e mantenho a porta do PostgreSQL sem publicação no computador.

Abra **http://127.0.0.1:8000/docs**. Para acompanhar ou encerrar:

```powershell
docker compose --env-file .env.docker ps
docker compose --env-file .env.docker logs --tail 50 api expiracao
docker compose --env-file .env.docker down
```

`down` encerra os serviços e mantém o volume do banco. Não use a opção `-v` se quiser preservar os dados. Para iniciar novamente, use `up --build -d --wait`.

Se a porta 8000 já estiver ocupada, altere `API_PORT` em `.env.docker`, por exemplo para 8001, e execute `up` novamente. O Swagger passará a usar essa porta. Para aplicar uma mudança no código, execute o mesmo comando de construção e início.

## Credenciais cargos e backup automático

Organizei o acesso por login e cargo. Guardo as senhas como hash e uso um token para identificar o usuário em cada chamada. Além do cargo, verifico a unidade do funcionário e o responsável pelo pedido.

Para conferir as permissões no Postman, preparei uma conta demonstrativa para cada cargo:

| Cargo         | E-mail de acesso               | O que permite                                                                                                                   |
| ------------- | ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------- |
| Cliente       | `cliente@demo.example.com`   | Criar e acompanhar os próprios pedidos e solicitar pagamento                                                                   |
| Atendente     | `atendente@demo.example.com` | Registrar compras para clientes ativos, solicitar pagamento e confirmar entregas na sua unidade                                 |
| Cozinha       | `cozinha@demo.example.com`   | Iniciar o preparo e marcar pedidos como prontos na sua unidade                                                                  |
| Gerente       | `gerente@demo.example.com`   | Consultar auditoria, ajustar estoque, manter ofertas e acompanhar etapas na sua unidade                                         |
| Administrador | `admin@demo.example.com`     | Atuar em todas as unidades, manter cadastros, registrar compras e pagamentos, ajustar estoque e solicitar estornos justificados |

Todas usam a senha `Raizes1234`, se mantida a configuração demonstrativa de `DEMO_PASSWORD`. Essas contas são criadas pela função `seed`, em `app/cli.py`. O cadastro público cria apenas clientes; os cargos dos funcionários não são escolhidos nessa rota.

Na coleção Postman, uso a **P01** para trocar de cargo: altero o e-mail no Body, mantenho `"senha": "{{demoPassword}}"` e clico em **Send**. Confiro o cargo retornado em `user.perfil`; o script guarda o novo token para as próximas chamadas. Para o estorno administrativo da P07, faço login com `admin@demo.example.com`. O token tem validade de 30 minutos; após o vencimento, repito o login na P01.

Para as cópias de segurança, acrescentei um serviço de backup no Compose. Uso uma rotina Python com `pg_dump`, ferramenta do PostgreSQL, para salvar a estrutura e os dados do banco. Faço uma cópia ao iniciar o serviço e repito a cada 24 horas enquanto ele estiver ativo. Guardo os arquivos em `backups/`, fora do contêiner do banco, e mantenho as sete cópias mais recentes. Só retiro uma cópia antiga depois de concluir a nova.

Posso ajustar o intervalo em `BACKUP_INTERVAL_SECONDS` e a quantidade em `BACKUP_KEEP`, no `.env.docker`. Para conferir o serviço ou gerar uma cópia sem esperar o próximo horário:

```powershell
docker compose --env-file .env.docker logs --tail 20 backup
docker compose --env-file .env.docker run --rm backup --uma-vez
Get-ChildItem backups
```

Para verificar a recuperação, uso um banco vazio separado, sem alterar os pedidos da demonstração. No exemplo abaixo, crio `raizes_restauracao_test` e recupero a cópia mais recente. Em uma nova verificação, escolho outro nome de banco vazio nos comandos de criação e restauração.

```powershell
$copiaBanco = (Get-ChildItem backups/raizes_*.dump | Sort-Object Name -Descending | Select-Object -First 1).Name
docker compose --env-file .env.docker exec db createdb -U raizes raizes_restauracao_test
docker compose --env-file .env.docker run --rm --entrypoint pg_restore -e PGDATABASE=raizes_restauracao_test backup --dbname=raizes_restauracao_test --exit-on-error --no-owner --no-acl "/backups/$copiaBanco"
docker compose --env-file .env.docker exec db psql -U raizes -d raizes_restauracao_test -c "SELECT count(*) FROM pedidos;"
```

As cópias permanecem no computador da instalação. Para proteger os dados também em caso de perda dessa máquina, preciso manter uma cópia em outro local.

## Como o pedido é atendido

Organizei o atendimento desde a escolha dos produtos até a entrega, com o pagamento confirmado antes de liberar o preparo. No código, separei as rotas em `app/api/routes.py`, as operações do pedido em `app/application/orders.py`, as tabelas em `app/infrastructure/models.py` e as regras de mudança de status em `app/domain/rules.py`.

1. O cliente entra e recebe um token. Ele identifica o usuário nas próximas chamadas.
2. O cliente consulta o cardápio de uma unidade e escolhe um produto.
3. A API calcula o total com o preço do cardápio e reserva os itens por 15 minutos.
4. O pagamento aprovado baixa o saldo físico e libera o pedido para a cozinha.
5. A cozinha muda para EM_PREPARO e depois PRONTO.
6. O atendente confirma ENTREGUE.

Implementei a reserva para evitar que dois clientes comprem a mesma última unidade enquanto aguardam o pagamento. Gravo pedido e reservas juntos e desfaço a criação inteira se faltar algum item. Para lidar com o reenvio de uma chamada, uso a chave `Idempotency-Key`: com a mesma chave e o mesmo conteúdo, devolvo o pedido existente, sem criar outra compra.

Para o pagamento, implementei um simulador com aprovação, recusa e indisponibilidade, sem cobrança real. No cancelamento anterior ao preparo, libero a reserva quando não houve pagamento; se o pedido já estiver pago, só devolvo o saldo após a aprovação do estorno simulado. Mantenho a reserva de um pagamento iniciado dentro do prazo até a conclusão da tentativa. Para retomar tentativas interrompidas do simulador, disponibilizei o comando `docker compose --env-file .env.docker exec api python -m app.cli reconcile`.

### Como o administrador resolve uma ocorrência

Dei ao administrador acesso às unidades e aos canais de venda para ajudar quando o atendimento comum não consegue concluir uma operação. Ele pode registrar uma compra para um cliente ativo, acompanhar o pagamento, corrigir o estoque com uma movimentação justificada e consultar o histórico das ações. Mantenho o cliente como titular da compra e registro quem realizou a operação.

Para um pedido em preparo, pronto ou entregue, permito ao administrador solicitar o estorno total na rota `POST /api/pedidos/{order_id}/cancelamentos`, informando uma justificativa de 5 a 240 caracteres. Um exemplo é:

```json
{
  "resultado": "APROVADO",
  "motivo": "Problema no atendimento confirmado com o cliente."
}
```

Só cancelo o pedido após a aprovação do estorno simulado. Nessa exceção, mantenho a baixa dos produtos, porque o alimento já pode ter sido preparado. Guardo a justificativa e o responsável na tentativa de estorno e registro a solicitação na auditoria. Se houver recusa ou indisponibilidade, preservo o estado do pedido para permitir uma nova tentativa. Uma repetição após a conclusão não gera outro estorno.

Para zerar um saldo, uso uma movimentação de saída com motivo, preservando o histórico e as quantidades já reservadas. Não apago registros de estoque ligados a compras. Pretendo acrescentar vouchers em uma próxima melhoria, após definir com o estabelecimento as regras de concessão e uso.

## Endpoints da API

Reuni abaixo as operações para consultar o funcionamento da API pelo repositório. O [contrato OpenAPI](docs/openapi/openapi.json) contém os campos de entrada e saída de cada rota. Com a aplicação em execução, uso o Swagger em **http://127.0.0.1:8000/docs** para enviar chamadas e conferir as respostas.

Nas operações protegidas, envio o token recebido no login no cabeçalho `Authorization: Bearer <token>`. O cliente acessa os próprios pedidos e os funcionários atuam na sua unidade. O administrador pode atuar em todas as unidades. Nos caminhos, `unit_id`, `product_id` e `order_id` são os identificadores da unidade, do produto e do pedido.

| Método | Rota                                                           | O que faz                                         | Acesso                                                                   |
| ------- | -------------------------------------------------------------- | ------------------------------------------------- | ------------------------------------------------------------------------ |
| POST    | `/api/usuarios`                                              | Cadastra um cliente                               | Público                                                                 |
| POST    | `/api/auth/login`                                            | Confere e-mail e senha e devolve o token          | Público                                                                 |
| GET     | `/api/usuarios/me`                                           | Consulta o perfil de quem está conectado         | Usuário autenticado                                                     |
| GET     | `/api/unidades`                                              | Lista as unidades ativas                          | Público                                                                 |
| POST    | `/api/unidades`                                              | Cadastra uma unidade                              | Administrador                                                            |
| POST    | `/api/produtos`                                              | Cadastra um produto                               | Administrador                                                            |
| PUT     | `/api/unidades/{unit_id}/cardapio/{product_id}`              | Define preço e ativa ou desativa a oferta local  | Gerente ou administrador                                                 |
| GET     | `/api/unidades/{unit_id}/cardapio`                           | Consulta preços e disponibilidade da unidade     | Público                                                                 |
| GET     | `/api/unidades/{unit_id}/estoque`                            | Consulta saldo físico, reserva e disponibilidade | Gerente ou administrador                                                 |
| POST    | `/api/unidades/{unit_id}/estoque/{product_id}/movimentacoes` | Registra entrada ou saída de estoque com motivo  | Gerente ou administrador                                                 |
| POST    | `/api/pedidos`                                               | Cria o pedido e reserva os produtos               | Cliente, atendente ou administrador                                      |
| GET     | `/api/pedidos`                                               | Lista os pedidos permitidos, com filtros          | Usuário autenticado, conforme seu acesso                                |
| GET     | `/api/pedidos/{order_id}`                                    | Consulta os dados de um pedido                    | Usuário autenticado, conforme seu acesso                                |
| PATCH   | `/api/pedidos/{order_id}/status`                             | Avança preparo, pedido pronto ou entrega         | Cozinha ou atendente conforme a etapa; gerente ou administrador          |
| POST    | `/api/pedidos/{order_id}/pagamentos`                         | Solicita o pagamento mock                         | Cliente, atendente ou administrador                                      |
| GET     | `/api/pedidos/{order_id}/pagamentos`                         | Consulta tentativas de pagamento e estorno        | Usuário autenticado, conforme seu acesso                                |
| POST    | `/api/pedidos/{order_id}/cancelamentos`                      | Cancela o pedido ou solicita estorno              | Cliente, atendente, gerente ou administrador, conforme a etapa do pedido |
| GET     | `/api/auditoria`                                             | Consulta o histórico das ações                 | Gerente ou administrador                                                 |
| GET     | `/health/live`                                               | Verifica se o processo da API responde            | Público                                                                 |
| GET     | `/health/ready`                                              | Verifica se a API consegue consultar o banco      | Público                                                                 |

As consultas de listas usam `page` e `limit`. Em `/api/pedidos`, também posso filtrar por `unidadeId`, `canalPedido` e `status`. O estorno após o início do preparo é permitido somente ao administrador, com justificativa.

### Criar o pedido

Neste exemplo, uso o cliente autenticado, a unidade 1 e uma tapioca de queijo do cardápio inicial. A API calcula o total pelo preço cadastrado. Envio `POST /api/pedidos`, com o token e o cabeçalho `Idempotency-Key: pedido-exemplo-001`:

```json
{
  "unidadeId": 1,
  "canalPedido": "APP",
  "itens": [
    {
      "produtoId": 1,
      "quantidade": 1
    }
  ]
}
```

Resposta **201**, com o pedido criado. Trecho do retorno:

```json
{
  "id": 1,
  "unidadeId": 1,
  "canalPedido": "APP",
  "status": "AGUARDANDO_PAGAMENTO",
  "total": "12.00",
  "itens": [
    {
      "produtoId": 1,
      "quantidade": 1,
      "precoUnitario": "12.00"
    }
  ]
}
```

Uso o identificador retornado nas próximas chamadas. Para uma nova compra, envio outra chave. Se repetir a mesma chave com os mesmos dados, a API retorna **200** e o pedido já registrado.

### Confirmar o pagamento mock

Com o pedido aguardando pagamento e a reserva válida, envio `POST /api/pedidos/1/pagamentos`, usando o token do cliente:

```json
{
  "resultado": "APROVADO"
}
```

Resposta **200**. Trecho do retorno:

```json
{
  "pedido": {
    "id": 1,
    "status": "RECEBIDO"
  },
  "operacao": {
    "tipo": "PAGAMENTO",
    "resultado": "APROVADO",
    "motivo": null
  }
}
```

Com `RECUSADO`, o pedido continua aguardando pagamento e não é liberado para a cozinha.

### Atualizar o status

Com o pedido em RECEBIDO, faço login como cozinha e envio `PATCH /api/pedidos/1/status` com esse token:

```json
{
  "status": "EM_PREPARO"
}
```

Resposta **200**. Trecho do retorno:

```json
{
  "id": 1,
  "status": "EM_PREPARO"
}
```

A cozinha pode avançar depois para PRONTO. O atendente confirma ENTREGUE quando o pedido estiver pronto. Uma mudança fora dessa sequência retorna **409**.

### Respostas de erro

Mantive o mesmo formato para os erros. Neste exemplo de falta de estoque, a API responde **409**:

```json
{
  "error": "ESTOQUE_INSUFICIENTE",
  "message": "Não há estoque disponível para os itens.",
  "details": [],
  "timestamp": "2026-11-23T05:04:32.827765+00:00",
  "path": "/api/pedidos",
  "requestId": "c48af75d-5ce6-4481-8c15-0dffdfacde47"
}
```

O horário e o `requestId` identificam cada chamada. A API também retorna **401** para token ausente ou inválido, **403** para cargo sem permissão, **404** para registro não encontrado e **422** para campos inválidos. A coleção do Postman permite conferir esses cenários.

## Conferir o funcionamento no Postman

Organizei uma coleção com 15 requisições para executar manualmente. Ela acompanha uma compra e permite conferir os erros esperados. O login, o pagamento, a atualização de status e a auditoria são reutilizados quando é necessário trocar o cargo ou verificar outro resultado. Por isso, 15 é a quantidade de requisições salvas na coleção; algumas são enviadas mais de uma vez durante o roteiro.

1. Importe `postman/raizes.postman_collection.json` no Postman Desktop. A coleção mantém 15 requisições em três pastas: **01 Atendimento** (P01–P08), **02 Validações** (P09–P12) e **03 Estoque sem saldo** (P13–P15).
2. Nas variáveis da coleção, confira `baseUrl` como `http://127.0.0.1:8000` e preencha `demoPassword` com `Raizes1234`, se manteve a configuração demonstrativa.
3. Execute cada requisição com **Send**, lendo a descrição e comparando o código HTTP e o corpo da resposta.
4. Em P01, comece com `cliente@demo.example.com`. O pequeno script da resposta guarda o token, sem enviar outras chamadas. Nas demais trocas de cargo, altere o e-mail e envie P01 novamente.

| Requisição | O que conferir                                     | Resposta esperada                                    |
| ------------ | -------------------------------------------------- | ---------------------------------------------------- |
| P01          | Entrar com o perfil escolhido                      | 200 e token de acesso                                |
| P02          | Consultar o cardápio                              | 200 com preços e disponibilidade                    |
| P03          | Criar um pedido                                    | 201 e AGUARDANDO_PAGAMENTO                           |
| P04          | Consultar pedidos do canal APP                     | 200 com pedidos do cliente e do canal APP            |
| P05          | Conferir recusa e aprovação do pagamento         | 200 com RECUSADO; depois 200 com APROVADO e RECEBIDO |
| P06          | Acompanhar preparo e entrega                       | 200 em cada etapa permitida                          |
| P07          | Resolver uma ocorrência com estorno               | 200, CANCELADO e estorno APROVADO                    |
| P08          | Conferir auditoria e restrição de acesso         | 200 como administrador; 403 como cliente             |
| P09          | Consultar pedidos sem autenticação               | 401                                                  |
| P10          | Enviar pedido sem canal                            | 422                                                  |
| P11          | Enviar quantidade negativa                         | 422                                                  |
| P12          | Solicitar produto inexistente                      | 404                                                  |
| P13          | Cadastrar produto para verificar indisponibilidade | 201                                                  |
| P14          | Oferecer o produto sem adicionar estoque           | 200                                                  |
| P15          | Tentar comprar o produto sem saldo                 | 409 e ESTOQUE_INSUFICIENTE                           |

### Caminho da compra

- P01 a P04: entre como cliente, consulte o cardápio, crie o pedido e confira a listagem pelo canal APP. A variável `produtoId` começa em 1; altere se escolher outro produto disponível. P03 guarda o identificador em `pedidoId`.
- P05: envie primeiro `RECUSADO`. O pedido deve continuar aguardando pagamento. Troque o campo para `APROVADO` e envie de novo: o pedido passa a RECEBIDO e os produtos são baixados.
- P06: faça login como `cozinha@demo.example.com` em P01. Envie `EM_PREPARO` e depois `PRONTO`, alterando o corpo manualmente. Entre como `atendente@demo.example.com` em P01 e envie `ENTREGUE` em P06.
- P07 e P08: entre como `admin@demo.example.com`. Solicite o estorno do pedido entregue com uma justificativa e consulte a auditoria. O alimento preparado continua baixado no estoque.

### Erros e falta de estoque

- Entre novamente como cliente em P01 e repita P08: o acesso à auditoria deve ser negado com 403.
- P09 não envia token e deve retornar 401. P10 e P11 verificam campo obrigatório e quantidade inválida (422); P12 usa um produto inexistente (404).
- Para P13 a P15, entre como administrador. Cadastre um produto em P13 e inclua sua oferta em P14. A nova oferta começa sem estoque. Em P15, tente comprá-lo para o cliente identificado no início do roteiro: a API deve responder 409, sem criar o pedido.

Senhas e tokens devem ficar ocultos nos prints. Registre método, rota, corpo relevante enviado, código HTTP e resposta. A variável `token` muda a cada login; o cadastro público não é usado para criar funcionários, pois esses perfis já foram preparados no seed. Antes de compartilhar a coleção, deixe `demoPassword`, `token` e os identificadores recebidos vazios.

As requisições guardam apenas o token e os identificadores necessários às próximas etapas. Não há envio automático de chamadas nem asserções automáticas: a conferência das respostas é manual. Respostas 401, 403, 404, 409 e 422 fazem parte dos cenários de erro; não indicam falha quando forem o resultado esperado.

Os prints das chamadas executadas estão organizados pelo identificador P01 a P15. A criação e a recuperação de backup podem ser conferidas pelos comandos da seção de cópias de segurança.

Guardo os prints em [docs/evidencias/postman](docs/evidencias/postman). Cada captura deve mostrar método, rota, entrada relevante, código HTTP e resposta.

## Horário de pico com Locust

Preparei uma jornada em `carga/locustfile.py` para observar o atendimento durante vários minutos. Cada usuário faz login, consulta o cardápio, cria um pedido, solicita pagamento mock aprovado e consulta o pedido pago. Há pausas de um a três segundos entre as ações. O cenário distribui as compras entre as unidades 1 e 2 e os canais APP, TOTEM, WEB e PICKUP.

O perfil `pico` controla os usuários automaticamente:

| Etapa            | Usuários ativos | Duração do patamar |
| ---------------- | ---------------- | -------------------- |
| Aquecimento      | 5                | 1 minuto             |
| Horário de pico | 250              | 10 minutos           |
| Recuperação    | 5                | 2 minutos            |

A subida ocorre a cinco usuários por segundo. O tempo de cada patamar começa depois de atingir a quantidade de usuários indicada. A execução completa leva aproximadamente 14 a 15 minutos. A API deve estar em execução antes de iniciar o gerador.

Primeiro, construo a imagem do gerador e preparo as contas demonstrativas:

```powershell
docker compose --env-file .env.docker --profile carga build carga

docker compose --env-file .env.docker exec api python -m app.cli seed --load-users 250
```

As unidades 1 e 2 precisam ter produtos ativos e estoque disponível. O seed cria o saldo inicial quando o banco está vazio; preparar as contas novamente preserva o estoque existente. Os pedidos e pagamentos deste ensaio ficam registrados no banco demonstrativo e os produtos pagos são baixados do estoque.

Para iniciar o teste e acompanhar o painel, executo:

```powershell
$relatorioPico = "carga/resultados/pico250-$(Get-Date -Format yyyyMMdd-HHmmss).html"

docker compose --env-file .env.docker --profile carga run --no-deps --rm --service-ports -e LOAD_PROFILE=pico carga python -m locust -f carga/locustfile.py --host http://api:8000 --autostart --autoquit 10 --stop-timeout 30 --html $relatorioPico
```

A variável `relatorioPico` usa a data e a hora para guardar cada execução em um arquivo diferente. O comando inicia a simulação automaticamente. Abro **http://127.0.0.1:8089** para acompanhar as operações, os usuários ativos, os tempos de resposta e as falhas. A porta 8089 pertence ao painel do Locust; a API continua na porta 8000. Se necessário, posso definir `LOCUST_PORT` em `.env.docker` para usar outra porta no painel.

Ao concluir, o gerador aguarda até 30 segundos pelas compras em andamento e encerra. O relatório HTML fica em `carga/resultados/`. Para as evidências, guardo a tabela de operações, os gráficos com o patamar de 250 usuários e os detalhes de eventuais falhas. O gerador confere também o conteúdo das respostas, incluindo o pagamento APROVADO e o pedido RECEBIDO.

Os resultados do ensaio completo serão registrados após sua execução. O preparo e a entrega são conferidos pelo Postman; esta jornada de carga acompanha a compra até a confirmação do pagamento e a consulta do pedido.

## Rajada de 250 pedidos

Para observar o atendimento quando várias compras começam juntas, executei uma rajada de 250 solicitações de criação de pedido. Usei `scripts/burst.py`, com a API e o PostgreSQL em Docker e quatro processos na API.

O script utiliza 250 contas demonstrativas, prepara seus tokens e sincroniza o início das compras na unidade 1, com uma unidade do produto 1 em cada pedido, pelo canal WEB. Cada solicitação recebe uma chave própria para identificar a compra.

Primeiro, preparo as contas de carga. Esse comando cadastra as contas que ainda não existem:

```powershell
docker compose --env-file .env.docker exec api python -m app.cli seed --load-users 250
```

Com a API em execução e pelo menos 250 unidades disponíveis do produto 1 na unidade 1, executo a rajada no banco demonstrativo:

```powershell
docker compose --env-file .env.docker --profile carga run --build --rm carga python -m scripts.burst
```

Ao terminar, o script solicita o cancelamento dos pedidos criados para liberar as reservas. O resumo aparece no terminal e fica salvo em `carga/resultados/burst250.json`. Cada nova execução substitui esse arquivo.

| Medição                   | Resultado registrado |
| --------------------------- | -------------------- |
| Solicitações de criação | 250                  |
| Pedidos criados             | 250 respostas 201    |
| Tempo p95                   | 1.844,71 ms          |
| Maior tempo                 | 1.957,65 ms          |
| Cancelamentos de limpeza    | 250 respostas 200    |

O p95 indica que 95% das criações foram concluídas em até aproximadamente 1,85 segundo nessa execução. A rajada avalia a criação de pedidos. Pagamento, preparo, entrega e permissões são conferidos pelo roteiro manual do Postman.

Guardei o print em [docs/evidencias/carga/rajada250.png](docs/evidencias/carga/rajada250.png) e o resumo da execução em [docs/evidencias/carga/burst250.json](docs/evidencias/carga/burst250.json).

Para conferir os dados após a carga, uso consultas que procuram saldos inválidos, reservas divergentes e pagamentos duplicados. O comando abaixo lê o banco e grava o resultado em `carga/resultados/integrity.json`:

```powershell
docker compose --env-file .env.docker --profile carga run --rm carga python -m scripts.check_integrity
```

## O que implementei e o que pretendo ampliar

Concentrei a implementação no caminho do pedido: consulta ao cardápio da unidade, reserva de produtos, pagamento simulado, preparo, entrega e cancelamento, incluindo o estorno administrativo após o preparo.

Como próximos passos, pretendo ampliar o atendimento com fidelidade, campanhas e relatórios da matriz, além de definir a anonimização automática dos dados. Na instalação em servidor, pretendo acrescentar recuperação após falha da máquina e proteção contra excesso de tentativas de login, considerando ferramentas como o Fail2ban.

Para preparar a configuração Docker, consultei as orientações sobre [imagem Python](https://docs.docker.com/guides/python/) e [ordem de início dos serviços](https://docs.docker.com/compose/how-tos/startup-order/).

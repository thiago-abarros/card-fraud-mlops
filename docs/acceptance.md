# Validação do laboratório

Os resultados abaixo foram observados no ambiente local com Docker Compose 2.38.2 em Apple Silicon. As interfaces constam no [relatório de evidências](evidencias.pdf). IDs e versões variam em outro ambiente. O [README](../README.md) contém os comandos de inicialização e a solução para download bloqueado.

| Critério | Como reproduzir | Evidência observada |
|---|---|---|
| Execução automática | Conferir o deployment `card-fraud/daily` no Prefect. Para um ensaio curto em ambiente separado, usar a configuração abaixo. | Execução sintética automática `01a29584-6bc4-7438-942d-f2235976f69d` concluída. Confirmadas a restauração de `0 7 * * *` e a zona `America/Sao_Paulo`. |
| Resiliência | `make smoke-failures`. Abrir os dois IDs retornados. | A falha transitória `4dda462f-98bf-4f04-bbec-69175c4db655` se recuperou. A persistente `9ae599da-6d37-49cf-a3d2-8923859899af` terminou com alerta após quatro tentativas. |
| Idempotência | Em terminais separados executar `make run` e `make replay SOURCE=local` com o ZIP verificado. Rodar [analytics.sql](../sql/analytics.sql). | Após os dois disparos a versão 3 permaneceu ativa, com 462 registros e 462 IDs distintos. |
| Modularização | `make ci` para Ruff, contratos, métricas, política e API. | 25 testes independentes aprovados. O teste de banco exige um lote demo e roda separadamente. |
| Persistência | `make demo` e `make smoke-rollback`. Depois reiniciar com volumes preservados e executar `make verify`. | Os testes de integração cobrem o rollback da feature store, a falha de gravação da fila e a retomada da sincronização com o MLflow. Após recriar os serviços, a API manteve a versão e o score reais. |
| Observabilidade | Comparar `make report` com os IDs da tabela `audit`, o Prefect e as tags MLflow. | Fluxo de ML `04ce6bf3-8d46-4c58-b394-c5ad57d4929d` e execução XGBoost `273a35995907401f953feff16aa2e200`. |
| Medalhão | `make data` e primeira consulta de [analytics.sql](../sql/analytics.sql). | 284.807 linhas, 492 fraudes e uma visão com 29 atributos. |
| MLOps | `make mlops` e `make verify`. Em seguida `make demo` e `make challenge`. | Promoção real, paridade nas duas rotas da API a 0,000001 e rejeição por empate na simulação `7e21a95a-b517-4746-b140-497bc58d4aeb`. |
| Reprodutibilidade | Em clone limpo, executar `docker compose up --build`, `make data SOURCE=demo`, `make mlops SOURCE=demo`, `make replay SOURCE=demo` e `make verify-demo`. | Clone local independente com volumes novos. As duas verificações do lote sintético retornaram o mesmo ID de treino e 13 revisões. |

## Agenda acelerada

No terminal do host, em um clone separado e com as portas livres, configure um projeto Compose próprio. A agenda curta deve ser usada apenas durante a demonstração sintética.

```sh
export COMPOSE_PROJECT_NAME=fraud-schedule-test
export PREFECT_PORT=14260 MLFLOW_PORT=15080 API_PORT=18060
SCHEDULE='* * * * *' SCHEDULE_SOURCE=demo make up
```

Aguarde a próxima virada de minuto e confira em Runs a execução automática. Para repor a agenda diária padrão no ambiente de teste e parar os serviços, use um terminal sem substituições persistentes de agenda no `.env`.

```sh
docker compose run --rm --no-deps setup
make down
unset COMPOSE_PROJECT_NAME PREFECT_PORT MLFLOW_PORT API_PORT
```

## Alcance dos testes

A [integração contínua](../.github/workflows/ci.yml) usa dados sintéticos. A execução real foi validada localmente. O teste da feature store usa PostgreSQL e uma transação externa sempre revertida. Os [testes de publicação](../tests/integration/test_release.py) usam tabelas temporárias do PostgreSQL e um registro MLflow isolado em SQLite. Uma chave duplicada durante o COPY deve preservar o campeão anterior sem marcar o candidato como aprovado. Um timeout simulado na escrita da etiqueta após o commit deve permitir a retomada sem repetir a avaliação nem duplicar a fila. A recuperação de uma intenção de promoção interrompida tem cobertura unitária. Uma interrupção física de máquina ou falha simultânea de banco e MLflow não foi simulada. A validação do Dev Container foi feita com o Compose combinado e o terminal do serviço `dev`.

A avaliação acadêmica atribui 30 pontos ao pipeline, 10 à documentação e 10 à apresentação. O [roteiro](pitch.md) prevê uma demonstração de 7min30. O vídeo e a postagem na plataforma da disciplina dependem da entrega final.

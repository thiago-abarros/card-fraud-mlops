# Pitch · Card Fraud MLOps

Roteiro de apresentação de até 9min30. Mostre o README, o terminal do Dev Container e as interfaces locais. Execute um comando por vez e identifique resultados históricos quando houver reaproveitamento.

| Tempo | Tela e ação | Fala sugerida |
|---|---|---|
| 00:00–00:40 | README e pergunta de negócio | Uma equipe consegue revisar cinco transações a cada mil. A base tem 284.807 registros e 492 fraudes. Queremos ordenar os casos para encontrar mais fraudes dentro desse orçamento. |
| 00:40–01:30 | README, bloco de clone e Compose. No host, `docker compose ps -a` | O projeto sobe com Docker Compose. O setup registra deployments e os healthchecks controlam a inicialização. O primeiro processamento pode baixar o Kaggle automaticamente. |
| 01:30–02:15 | VS Code, configuração do Dev Container e Makefile. Execute `make status` | O Dev Container oferece Python 3.12, uv, make, Ruff, pytest e SQLTools. O código fica montado em /app. O Makefile adapta os comandos ao host ou ao contêiner. Make status verifica os serviços e mostra as URLs. A referência dos subcomandos está em docs/makefile.md. |
| 02:15–03:10 | Diagrama do README e Prefect → Deployments | Bronze preserva o CSV, Silver valida tipos e identidade, Gold produz janelas e agregados. A feature store publica atributos offline em Parquet e online em PostgreSQL. O Prefect coordena dois fluxos independentes e o fluxo diário às 07h de Brasília. Escolhemos sua composição em Python. Airflow também atenderia, mas o projeto já dispõe de um orquestrador adequado. |
| 03:10–04:10 | Terminal com `make replay SOURCE=local` se o ZIP estiver disponível, ou `make data`. Abra o link no Prefect | A identidade por hash e posição preserva linhas iguais da origem e estabiliza o reprocessamento. A publicação expõe o manifesto e os atributos da mesma versão. Replay força reconstrução e reconciliação. |
| 04:10–05:00 | SQLTools, conexão Fraud analytics, consultas de sql/analytics.sql | O contrato possui 29 atributos. O treino lê Parquet e a API consulta os vetores online por dataset e transaction_id. Os rótulos ficam separados. As consultas mostram os dados materializados e os agregados. |
| 05:00–06:10 | `make mlops`, Prefect e MLflow → Experiments → card-fraud-real → Training runs | Comparamos referência constante, regressão logística, Random Forest e XGBoost. A divisão temporal reserva o teste. Selecionamos pela Average Precision e recall no orçamento de revisão. Se aparecer SKIPPED_UNCHANGED, o fluxo reutilizou a comparação confirmada. Abra os treinos históricos para mostrar métricas e parâmetros. |
| 06:10–07:00 | MLflow → Models → card-fraud-real, depois `make verify` e Swagger em http://localhost:8060/docs | Cada versão registrada aponta para um artefato de treinamento. O alias champion identifica o modelo aprovado. O comando confere a fila e os endpoints. No Swagger, consulte GET /transactions/{transaction_id} com o ID retornado e space=real. A resposta mostra versão, dataset e score. |
| 07:00–08:15 | SQLTools, consulta da fila. Execute `make run SOURCE=local` e repita a consulta. Mostre logs de `make smoke-failures` previamente executado e rode `make smoke-rollback` | A fila mantém os mesmos IDs após reprocessamento. As tentativas ficam na auditoria. A simulação sintética demonstra retries e alerta. Os testes de integração verificam rollback e retomada da publicação. |
| 08:15–08:45 | Resultado de `make verify` | No teste histórico, 462 revisões encontraram 94 das 115 fraudes. O recall foi 81,74%, com 368 falsos alertas e 21 fraudes fora da fila. A base cobre dois dias de 2013 e a proposta apoia revisão humana. |
| 08:45–09:30 | README e referência do Makefile | Agenda e disparo, resiliência, idempotência, modularidade, persistência e observabilidade estão demonstrados. O Compose e o lockfile permitem reproduzir o ambiente. Make ci verifica código e testes. |

## Preparação

Abra o projeto com **Dev Containers: Reopen in Container**. No terminal do contêiner execute `make status`, `make ci` e `make verify` após concluir o experimento. Para reproduzir com dados reais, execute `make data` e `make mlops` antes da verificação. O primeiro treino pode demorar. Para dados locais use `SOURCE=local` com o ZIP em data/creditcard.zip. Use o terminal do host para comandos Docker.

## Cuidados durante a gravação

- Em `SKIPPED_UNCHANGED`, diga que a execução concluiu reutilizando o resultado. Mostre uma execução histórica de treinamento e identifique sua data.
- Um run do MLflow registra um treinamento. Uma versão do registry identifica o artefato registrado. O alias champion pode apontar para qualquer versão aprovada.
- Se uma promoção for rejeitada, mostre a decisão e explique a preservação do campeão. Confira os valores atuais com `make verify`.
- Para demonstrar falhas, prepare `make demo` e `make smoke-failures` antes da gravação. A falha persistente é intencional. Consulte [as evidências](acceptance.md).
- O vídeo final deve durar de 5 a 10 minutos. Inclua seu link e instruções de acesso na documentação de entrega.


## Como explicar as decisões durante a apresentação

Na etapa de arquitetura, siga o diagrama do README da origem até a API. Mostre que o manifesto liga os arquivos Parquet aos vetores online da mesma versão.

> Se uma linha vier com um valor inválido, a Silver impede a publicação do lote. Assim conseguimos investigar a origem na Bronze e preservar a versão já publicada. A Gold organiza os dados em janelas para treino e análise.

Ao mostrar Prefect, explique a passagem do identificador do lote.

> Se dois lotes forem publicados próximos um do outro, cada execução de MLOps recebe o ID do lote que iniciou seu fluxo. Isso permite reproduzir a comparação e investigar a execução pela auditoria.

No MLflow, mostre o alias champion e as versões candidatas.

> Uma versão nova só assume o alias quando atende à política de seleção. Se a comparação empatar ou piorar uma métrica, preservamos o campeão. A versão e os parâmetros continuam disponíveis para análise.

Na API, explique o valor operacional.

> A consulta por ID recupera os atributos online e calcula o score com o campeão. No lote, ordenamos os scores e limitamos a fila à capacidade de revisão. A equipe pode investigar os casos selecionados.

Use estes exemplos dentro dos minutos indicados na tabela. A [documentação de arquitetura](architecture.md) detalha os custos, limites e cenários de recuperação.

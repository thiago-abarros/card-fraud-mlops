# Arquitetura e decisões

## Como a solução funciona

O objetivo é produzir uma fila de transações para revisão humana dentro de um orçamento de cinco por mil. O laboratório usa um conjunto histórico para simular a chegada de dados e comparar modelos. A fila é persistida para análise e a API permite consultar a pontuação de uma transação.

```mermaid
flowchart TD
    SRC["Kaggle ou ZIP local"] --> B["Bronze · CSV verificado"]
    B --> S["Silver · contrato, tipos e identidade"]
    S --> G["Gold · janelas e agregados"]
    G --> P["Publicação da versão e manifesto"]
    P --> OFF["Feature store offline · Parquet"]
    P --> ON["Feature store online · PostgreSQL"]
    OFF --> T["Treino e validação dos candidatos"]
    T --> M["MLflow · runs e versões"]
    M --> D{"Política de promoção"}
    D -->|Aprovado| C["Alias champion e fila"]
    D -->|Rejeitado| R["Preservar campeão"]
    C --> API["FastAPI · inferência"]
    ON --> API
```

O Prefect coordena as etapas e passa o identificador do dataset entre os fluxos. O volume lake guarda os arquivos. O PostgreSQL mantém os metadados, atributos online, fila e auditoria. O MLflow guarda os registros de treinamento e os artefatos de modelos. A API usa o alias aprovado para carregar o modelo e consultar os atributos.

### Decisões e situações de uso

| Decisão | Quando gera valor | Custo ou limite |
|---|---|---|
| Medalhão | Se um lote tiver preço inválido ou esquema inesperado, a Silver rejeita a publicação. A Bronze permite investigar a origem e repetir o tratamento. | Mantemos arquivos intermediários e verificações de reconciliação. |
| Feature store com contrato versionado | Ao consultar um ID pela API, os atributos vêm da mesma versão usada no experimento. A comparação offline/online detecta diferenças de ordem ou valor. | O laboratório materializa online apenas a janela de teste. Não há histórico por cliente. |
| Prefect | A equipe pode republicar dados ou comparar modelos separadamente. Na rotina diária, o fluxo transmite o ID exato do lote ao treino. | Servidor e worker precisam estar ativos. Airflow também atenderia com outra organização dos fluxos. |
| PostgreSQL | Se uma gravação da fila falhar, a transação e a recuperação preservam o resultado aprovado. Restrições e locks protegem publicações concorrentes. | O banco local exige manutenção e não oferece alta disponibilidade. |
| MLflow e política de promoção | Um candidato mais recente pode perder na validação. O alias champion continua apontando para a versão aprovada e a decisão fica registrada. | MLflow e PostgreSQL não compartilham transação. A retomada reconcilia a publicação. |
| Separação temporal | Um modelo treinado em transações anteriores é avaliado em uma janela posterior. Isso aproxima a avaliação do uso com novos lotes. | Dois dias de dados não medem sazonalidade nem garantem desempenho futuro. |
| API e fila em lote | A API permite investigar uma transação; a fila ordena o lote conforme a capacidade da equipe. | O score não é uma probabilidade calibrada. A decisão final é humana. |
| Docker, uv e Makefile | Um avaliador consegue subir os serviços, executar a mesma versão das dependências e repetir verificações pelo terminal. | A primeira execução depende de imagens, pacotes e acesso à fonte. |

**Exemplo de ponta a ponta.** Se a mesma entrada for processada duas vezes, a identidade da versão permite reaproveitar a publicação. Se o código de transformação mudar, uma nova identidade permite comparar o resultado. Se o novo modelo não superar a política, o fluxo pode concluir com a decisão de preservar o campeão. Para investigar, consulte o estado no Prefect, os experimentos no MLflow e a auditoria no PostgreSQL.

## Por que Prefect?

O projeto precisa atender a três situações operacionais. A equipe de dados pode corrigir e republicar um lote. A equipe de ML pode comparar modelos com uma versão já publicada. A rotina diária precisa executar as duas etapas em ordem e preservar a identidade do lote. O Prefect permite registrar os mesmos fluxos Python como deployments independentes e chamá-los como subfluxos na execução diária. Assim, o caminho manual e o agendado compartilham as mesmas regras de validação e publicação.

| Deployment | Disparo | Entrada e resultado |
|---|---|---|
| `medallion/data` | `make data` | Lê a origem, prepara Bronze, Silver e Gold, publica a visão de atributos e devolve o ID da versão. |
| `model-lifecycle/mlops` | `make mlops` | Lê a versão indicada ou a publicação mais recente do ambiente. Compara os candidatos e registra a decisão de promoção. |
| `card-fraud/daily` | `make run` ou 07h em Brasília | Executa os dois subfluxos. Passa explicitamente o ID devolvido pelo primeiro ao segundo. É o único deployment com agenda própria. |

**Exemplo de consistência.** Se uma execução diária publicar o lote A e outra execução publicar B logo depois, o treino da primeira ainda receberá A. Se a publicação de A falhar, o fluxo pai para antes do treino. A agenda é diária, mas a fonte histórica é fixa. O reprocessamento sem mudanças reaproveita os resultados confirmados.

**Por que orquestrar em Python?** A função de ingestão distingue falhas transitórias de violações do contrato. A tarefa Bronze aplica [retentativas seletivas](https://docs.prefect.io/v3/how-to-guides/workflows/retries). Na comparação, o fluxo [submete os treinos concorrentes](https://docs.prefect.io/v3/how-to-guides/workflows/run-work-concurrently) e aguarda os quatro resultados. Se um treino falhar, a promoção não recebe uma comparação incompleta. O limite de dois treinos por execução controla o uso de CPU e memória no notebook.

**Como investigar uma falha?** O Prefect mostra a etapa, as tentativas e o estado da execução. O MLflow permite conferir quais parâmetros, métricas e artefatos determinaram a escolha. O PostgreSQL registra qual lote e qual decisão foram confirmados. Por exemplo, `REJECTED_REGRESSION` com o fluxo concluído significa que a comparação foi válida e o campeão foi preservado. Um fluxo `Failed` exige investigar o erro operacional.

O custo dessa escolha é manter servidor, worker e banco ativos para cumprir a agenda. O pool de processos executa no host do laboratório e não oferece recuperação automática se o computador estiver desligado. A idempotência depende das chaves e transações da aplicação. Veja [os fluxos](../src/card_fraud/orchestration/flows.py) e [o registro dos deployments](../src/card_fraud/orchestration/deploy.py).

## Separação entre engenharia de dados e MLOps

As transformações de dados são independentes dos estimadores. A esteira de ML lê a feature store pelo contrato `transaction_risk_v1`. Ela pode ser disparada sem download da fonte. O fluxo agendado vincula os dois pelo identificador imutável do dataset. Nenhum DataFrame atravessa a fronteira do Prefect.

```mermaid
flowchart LR
    U["Prefect server"] --> W["Worker · process"]
    U --> P[("Postgres · prefect")]
    W --> L["Volume lake"]
    W --> F[("Postgres · fraud")]
    W --> M["MLflow Tracking e Registry"]
    M --> A["Volume artifacts"]
    M --> D[("Postgres · mlflow")]
    S["FastAPI"] --> M
    S --> F
    W --> S
```

| Módulo | Responsabilidade |
|---|---|
| [contracts.py](../src/card_fraud/contracts.py) | Campos, versão da visão, origem aprovada e identidades. |
| [data](../src/card_fraud/data) | Adaptadores da fonte e transformações de Bronze a Gold. |
| [feature_store.py](../src/card_fraud/feature_store.py) | Registro, materialização, recuperação offline e consulta online. |
| [db.py](../src/card_fraud/db.py) e [SQL](../sql/schema.sql) | Sessões, locks, auditoria, chaves e índices. |
| [mlops](../src/card_fraud/mlops) | Estimadores, política independente de serviços, tracking e publicação. |
| [orchestration](../src/card_fraud/orchestration) | Tasks, dependências, paralelismo, retries, hooks e deployments. |
| [serving](../src/card_fraud/serving) | Validação dos vetores, consulta por ID e cache por versão. |
| [operate.py](../scripts/operate.py) | Cliente de operação e conferência de ponta a ponta. |

O desenho separa domínio, casos de uso e adaptadores por responsabilidade. A política e as transformações podem ser testadas sem servidor. Prefect 3.7.6 orquestra Python em um pool de processos com dois fluxos concorrentes. Cada fluxo de ML possui limite de duas tarefas em paralelo e cada estimador usa um thread. O MLflow 3.18.1 centraliza as métricas e o ciclo de vida dos artefatos. O Postgres usa três bancos com usuários separados no mesmo serviço local. Volumes Docker atendem a uma máquina. Um cluster precisaria de armazenamento compartilhado e controle de acesso.

## Contratos e persistência

| Camada | Identidade e conteúdo | Garantia |
|---|---|---|
| Bronze | CSV da versão 3, identificado pelo SHA-256, ou fonte sintética determinística | Baixar em diretório temporário, verificar tamanho e digest e substituir atomicamente. A rotina diária valida e reutiliza a cópia verificada. |
| Silver | Um registro por digest do CSV e posição original, tempo em segundos, valor decimal, alvo binário e componentes numéricos | Conferir ordem temporal, campos, tipos, finitude e precisão. Gravar índices e motivo em quarentena para violações de linha. Rejeitar o lote inteiro antes da publicação. |
| Gold | Agregados por hora relativa, atributos por janela e rótulos em Parquet separado | Conferir totais e chaves. Cada tentativa escreve em diretório próprio. O leitor recebe apenas a versão confirmada. |
| Feature store | `datasets.manifest` contém colunas, digest dos arquivos, divisão, versão da visão e ID do fluxo | `offline` recupera atributos e rótulos alinhados por ID. `online_features` materializa somente os 29 atributos da janela de teste, sem rótulo, para simular o consumo. |
| Registro e fila | Chave de experimento, algoritmo, ID da execução, versão MLflow e posição | Uma linha por algoritmo no treino e uma por posição e transação no experimento aprovado. |

A feature store é uma implementação local sobre Parquet e PostgreSQL. O caso de uso tem uma observação por transação, sem histórico por cliente. Não há junções com atributos calculados depois do evento. Os agregados horários incluem rótulos e ficam exclusivamente no consumo analítico.

### Reprocessamento

A identidade da versão de dados considera a fonte, a visão, o lockfile e o conteúdo dos módulos de dados e contratos. O treino incorpora a versão dos dados, digest dos módulos de ML e o cenário. Mudanças de lógica ou dependências geram nova identidade. `make replay` reconstrói o lote em diretório separado e compara os hashes antes de reaproveitar uma versão íntegra. Para testar sem rede, use `make replay SOURCE=local` com o ZIP local.

Locks consultivos do PostgreSQL serializam a preparação por lote, o treinamento por configuração e a publicação por modelo. A transação da feature store publica o ponteiro para Parquet, a tabela horária e os vetores online em conjunto. A fila só é confirmada com a decisão aprovada. A auditoria continua registrando cada tentativa.

### Recuperação e limites

1. Uma falha de rede, HTTP 429 ou 5xx na Bronze admite três novas tentativas com esperas de 2, 4 e 8 segundos. Há timeouts de conexão e leitura. Erros permanentes interrompem a execução. Hooks de falha registram alerta simulado.
2. O MLflow mantém quatro execuções por comparação completa. A referência permanece no tracking. Os três candidatos são registrados com aliases próprios. O registro consulta o ID da execução antes de criar uma versão.
3. A publicação grava `PENDING` e a versão anterior. O teste reservado e uma previsão de verificação na API usam a versão candidata. Só após a comparação do score o alias muda. Enquanto houver pendência, os endpoints públicos consultam o campeão anterior.
4. Se a gravação da fila falhar, a recuperação restaura o alias anterior e remove a intenção pendente. A próxima publicação reconcilia intenções deixadas por interrupções. O PostgreSQL confirma a fila e a decisão em uma única transação antes de o MLflow receber a etiqueta `APPROVED`. Se a escrita da etiqueta falhar depois do commit, o fluxo sinaliza a falha e mantém a versão confirmada. Ao repetir o mesmo experimento, o fluxo sincroniza a etiqueta com a decisão persistida sem recriar a fila. Uma nova decisão de desempenho inferior conserva o campeão. O serviço responde 503 se não puder consultar o registro ou não houver versão compatível.

O banco, o sistema de arquivos e o MLflow não compartilham transação. Uma queda abrupta pode deixar arquivos sem referência e execuções de tracking sem confirmação no banco. A identidade do resultado publicado é preservada. A indisponibilidade do host ou dos volumes requer intervenção. A solução é voltada ao laboratório, sem alta disponibilidade, credenciais de produção ou bloqueio de compras.

## Operação

A configuração [Compose](../compose.yaml) executa `setup` depois que Prefect e MLflow ficam saudáveis. O serviço cria o esquema da aplicação, registros, pool e deployments. O worker inicia quando a API está viva, mesmo sem modelo. O Prefect usa a agenda local em `America/Sao_Paulo`. Os registros do worker e os campos temporais do banco usam UTC. A UI pode exibir o fuso do navegador. Use `flow_run_id` na auditoria e nas tags do MLflow para correlacionar os eventos.

Referências técnicas utilizadas no desenho incluem [deployments em Python](https://docs.prefect.io/v3/how-to-guides/deployments/deploy-via-python) e [versões e aliases do MLflow](https://mlflow.org/docs/latest/ml/model-registry/workflow/).

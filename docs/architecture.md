# Arquitetura e decisões

## Separação entre engenharia de dados e MLOps

O fluxo de dados não importa estimadores. A esteira de ML lê a feature store pelo contrato `transaction_risk_v1`. Ela pode ser disparada sem download da fonte. O fluxo agendado vincula os dois pelo identificador imutável do dataset. Nenhum DataFrame atravessa a fronteira do Prefect.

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
4. Uma exceção na publicação restaura o alias anterior e remove a intenção pendente. A próxima publicação reconcilia intenções deixadas por interrupções. Uma nova decisão de desempenho inferior conserva o campeão. O serviço responde 503 se não puder consultar o registro ou não houver versão compatível.

O banco, o sistema de arquivos e o MLflow não compartilham transação. Uma queda abrupta pode deixar arquivos sem referência e execuções de tracking sem confirmação no banco. A identidade do resultado publicado é preservada. A indisponibilidade do host ou dos volumes requer intervenção. A solução é voltada ao laboratório, sem alta disponibilidade, credenciais de produção ou bloqueio de compras.

## Operação

A configuração [Compose](../compose.yaml) executa `setup` depois que Prefect e MLflow ficam saudáveis. O serviço cria o esquema da aplicação, registros, pool e deployments. O worker inicia quando a API está viva, mesmo sem modelo. O Prefect usa a agenda local em `America/Sao_Paulo`. Os registros do worker e os campos temporais do banco usam UTC. A UI pode exibir o fuso do navegador. Use `flow_run_id` na auditoria e nas tags do MLflow para correlacionar os eventos.

Referências técnicas utilizadas no desenho incluem [deployments em Python](https://docs.prefect.io/v3/how-to-guides/deployments/deploy-via-python) e [versões e aliases do MLflow](https://mlflow.org/docs/latest/ml/model-registry/workflow/).

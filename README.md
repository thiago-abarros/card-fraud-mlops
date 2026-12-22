# Card Fraud MLOps

**Quantas fraudes uma equipe encontraria revisando apenas cinco transações a cada mil?**

Neste experimento histórico, o XGBoost identificou **94 das 115 fraudes** com 462 revisões. Restaram 21 fraudes fora da fila e 368 revisões de transações legítimas. O orçamento de 0,5% é uma hipótese didática. Os dados cobrem dois dias de 2013. O projeto simula apoio à revisão humana e não autoriza bloqueios reais.

[Relatório de execução](docs/evidencias.pdf) · [Por que Prefect?](docs/architecture.md#por-que-prefect) · [Arquitetura](docs/architecture.md) · [Modelagem e Kaggle](docs/modeling.md) · [Testes e critérios](docs/acceptance.md) · [Roteiro do pitch](docs/pitch.md)

## Dois pipelines, um contrato

```mermaid
flowchart TD
  subgraph DE["Engenharia de dados · medallion/data"]
    A["Kaggle v3 ou ZIP local"] --> B["Bronze · CSV com SHA-256"]
    B --> S["Silver · tipagem e identidade"]
    S --> G["Gold · janelas e agregados horários"]
  end
  subgraph FS["Feature store · transaction_risk_v1"]
    G --> F["Publicar versão · manifesto e contrato de 29 atributos"]
    F --> OFF["Offline · Parquet de treino, validação e teste"]
    F --> ON["Online · PostgreSQL · vetores da janela de teste"]
  end
  subgraph ML["MLOps · model-lifecycle/mlops"]
    OFF --> T["Treino · referência + três candidatos"]
    T --> V["MLflow · validação e registro"]
    V --> D{"Superou a política?"}
    D -->|Sim| C["Teste reservado e verificação da API"]
    D -->|Não| R["Preservar modelo ativo"]
    C --> P["Publicar @champion e fila"]
  end
  P --> API["FastAPI · score e versão"]
  ON -->|Consulta por dataset e transaction_id| API
```

A **feature store** conecta a engenharia de dados ao MLOps por uma versão de dataset e pelo contrato `transaction_risk_v1`, com 29 atributos. A leitura **offline** usa Parquet para treino, validação e teste, com os rótulos em arquivos separados. A leitura **online** consulta `online_features` no PostgreSQL por `(dataset, transaction_id)` para atender `GET /transactions/{transaction_id}`. Neste laboratório, os vetores online são os da janela de teste. O manifesto publicado em `datasets` permite localizar os arquivos da mesma versão; `POST /predict` recebe os atributos diretamente na requisição.

O Prefect agenda `card-fraud/daily` às **07h de Brasília**. Ele chama os dois fluxos com a mesma versão dos dados. Também é possível publicar a Gold sem treinar ou executar MLOps sobre uma versão já publicada. O conjunto é estático. Uma execução diária sem mudanças registra `SKIPPED_UNCHANGED` e reaproveita o trabalho confirmado.

## Reprodução do zero

Use Git e Docker Compose v2 recente com suporte a `--wait` e `!reset`. Testado em Apple Silicon com Compose 2.38.2 e cerca de 10 GB disponíveis para o Docker. A primeira construção baixa imagens e dependências. Os serviços são locais e usam portas em loopback, sem autenticação nas UIs. As senhas de demonstração do Postgres só valem para a rede do laboratório.

```sh
git clone https://github.com/thiago-abarros/card-fraud-mlops.git
cd card-fraud-mlops
```

### Pelo VS Code

1. Com Docker ativo, abra a pasta no VS Code com a extensão Dev Containers. Execute **Dev Containers: Reopen in Container**. O Compose inicia os serviços e o ambiente de desenvolvimento inclui uv, Python 3.12, make, Ruff e SQLTools.
2. No terminal integrado, rode `make status` e `make ci`. A API pode estar saudável antes de existir um campeão. Nessa situação `/ready` responde 503.
3. Execute a sequência abaixo no mesmo terminal. Use as URLs impressas por `make status`. O Compose publica as portas e o VS Code não precisa encaminhá-las.

### Pelo terminal da máquina

Com make instalado, execute `make up`. Outra opção é `docker compose up --build` e, em outro terminal, `docker compose ps -a`. O serviço `setup` conclui com código 0. Aguarde o worker saudável. Sem make, use `docker compose exec -T worker python scripts/operate.py run` e depois troque `run` por `verify`.

### Experimento real

```sh
make status
make data
make mlops
make report
make verify
```

| Onde conferir | O que procurar |
|---|---|
| [Prefect](http://localhost:4260) | Em Runs, abrir `medallion` e `model-lifecycle`. Conferir Bronze, Silver, Gold e publicação, depois quatro treinos e uma decisão final. |
| [MLflow](http://localhost:5080) | No experimento `card-fraud-real`, comparar `validation_ap` e `validation_recall_at_k`. Em Models, abrir o modelo de mesmo nome e procurar o alias `champion` e os três aliases `challenger_*`. |
| [FastAPI](http://localhost:8060/docs) | Consultar `GET /ready` e `GET /transactions/{transaction_id}` com o ID retornado por `make verify`. `POST /predict` recebe somente os 29 atributos. |
| SQLTools | Usar a conexão Fraud analytics e executar [as consultas](sql/analytics.sql). |

`make run` executa os dois fluxos em sequência, vinculados a um fluxo pai. `make replay` força nova leitura da fonte e reconcilia os arquivos mantendo a identidade lógica. `make verify` verifica contagens e compara a primeira posição da fila com os dois endpoints. Se a política rejeitar todos os candidatos sem campeão prévio, confira a decisão com `make report`. A verificação da API exige um campeão.

### Demonstração sem baixar dados do Kaggle

Com as imagens construídas, o modo sintético usa outra área do volume, outro experimento e outro modelo registrado. Na API, selecione `space=demo`.

```sh
make demo
make verify-demo
make challenge
make smoke-rollback
make smoke-failures
```

A primeira execução sintética aprova um campeão. O desafio repete os candidatos com outra chave de experimento e empata com o campeão, gerando `REJECTED_REGRESSION`. Repetições do mesmo desafio são reaproveitadas. O teste de rollback injeta uma chave repetida no último COPY e confere a versão anterior. O último comando gera intencionalmente um fluxo recuperado e outro **Failed** depois de três retentativas. A simulação de erro só é permitida no ambiente sintético.

### Caso o download seja bloqueado

Obtenha a versão 3 em [Credit Card Fraud Detection](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud). O ZIP deve conter `creditcard.csv`. Guarde-o no diretório ignorado `data`. O SHA-256 do CSV é verificado antes da publicação.

```sh
mkdir -p data
curl -fL --retry 3 'https://www.kaggle.com/api/v1/datasets/download/mlg-ulb/creditcardfraud?datasetVersionNumber=3' -o data/creditcard.zip
make run-local
make verify
make replay SOURCE=local
```

Para auditar só a origem, rode `python3 scripts/profile_source.py data/creditcard.zip` com Python 3.11+ e compare com o [perfil de referência](docs/source-profile.json). Se o Kaggle pedir login, baixe pelo navegador. Nunca grave tokens no repositório.

## Desenvolvimento e operação

### O que vem no Dev Container

Ao abrir com **Dev Containers: Reopen in Container**, o VS Code usa o serviço `dev` de `compose.yaml` com os ajustes de `.devcontainer/compose.yaml`. O ambiente inclui

- Python 3.12, uv 0.8.17 e o ambiente virtual em `/opt/venv`, com dependências de execução e desenvolvimento instaladas pelo lockfile.
- make, Git, curl e cliente PostgreSQL. Ruff e pytest vêm das dependências de desenvolvimento.
- Extensões Python, Ruff, YAML, TOML, SQLTools e driver PostgreSQL. A conexão de laboratório **Fraud analytics** aponta para o serviço `db`.
- Código montado em `/app`, dados locais em `/input` e volume compartilhado em `/lake`. O terminal já recebe as URLs e a configuração dos serviços.

O Compose também inicia PostgreSQL, Prefect, MLflow, worker e API. O serviço `setup` registra os deployments e termina com código 0. O Dev Container executa `uv sync --locked && make status` na criação. A API recarrega ao editar `src` no ambiente de desenvolvimento. Novos runs do worker leem o código montado. Reconstrua as imagens ao alterar dependências ou configuração.

### Referência dos comandos Make

Consulte [a referência completa](docs/makefile.md) para ver os comandos executados, parâmetros e efeitos. `make help` lista os alvos. No host, os comandos de operação usam o worker e os de desenvolvimento usam um contêiner `dev` temporário. Dentro do Dev Container, executam diretamente com uv. `make up`, `make down` e `make logs` exigem o terminal do host.

O comando `make down` preserva os volumes. Para alterar portas, copie `.env.example` para `.env`, ajuste os valores e recrie os serviços. Confirme os endereços com `make status`. O PostgreSQL não publica porta no host.

O [roteiro de demonstração](docs/pitch.md) descreve a apresentação. A gravação e a entrega acadêmica ainda estão pendentes.

## Fonte

*Credit Card Fraud Detection*, Machine Learning Group da Université Libre de Bruxelles e Worldline, via [Kaggle](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud). O [catálogo de dados](https://www.kaggle.com/api/v1/datasets/view/mlg-ulb/creditcardfraud) informa “Database: Open Database, Contents: Database Contents”. O repositório contém código, contagens e evidências, sem o arquivo de transações.

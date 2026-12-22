# Referência do Makefile

Execute os comandos na raiz do projeto. `SOURCE` aceita `kaggle` (padrão), `local` ou `demo`. A origem local usa `data/creditcard.zip`. O cenário demo usa um espaço separado.

## Como os comandos são executados

No Dev Container, `RUN` significa `uv run --locked python scripts/operate.py` e `DEV` significa `uv run --locked`. No host, `RUN` significa `docker compose exec -T worker python scripts/operate.py` e `DEV` significa `docker compose run --rm --no-deps dev uv run --locked`. A tabela usa essas abreviações para mostrar os argumentos de cada receita.

| Comando | Subcomandos | O que faz |
|---|---|---|
| `make` ou `make help` | Quatro comandos `echo` | Mostra os alvos e a opção SOURCE. |
| `make up` | `docker compose --profile dev build dev` e `docker compose up --build -d --wait worker` | No host, constrói o ambiente de desenvolvimento e inicia os serviços, aguardando o worker. |
| `make down` | `docker compose --profile dev down` | No host, encerra os serviços e preserva os volumes. |
| `make logs` | `docker compose logs --tail 100 -f worker api` | No host, acompanha os logs do worker e da API. Ctrl+C encerra o acompanhamento. |
| `make status` | `RUN status --source $(SOURCE)` | Verifica os serviços e mostra URLs e auditoria. |
| `make data` | `RUN data --source $(SOURCE)` | Dispara a pipeline de dados e mostra a auditoria. |
| `make mlops` | `RUN mlops --source $(SOURCE)` | Dispara a comparação e a política de promoção sobre a versão publicada. |
| `make run` | `RUN run --source $(SOURCE)` | Dispara o fluxo integrado de dados e MLOps. |
| `make run-local` | `RUN run --source local` | Executa o fluxo integrado com o ZIP local. |
| `make replay` | `RUN run --source $(SOURCE) --refresh` | Reconstrói os dados e reconcilia o resultado. |
| `make report` | `RUN report --source $(SOURCE)` | Consulta auditoria, métricas dos candidatos e manifesto. |
| `make verify` | `RUN verify --source $(SOURCE)` | Reconcilia contagens e compara a fila com as duas rotas da API. Requer campeão aprovado. |
| `make demo` | `RUN run --source demo` | Executa a pipeline com dados sintéticos. |
| `make verify-demo` | `RUN verify --source demo` | Verifica o campeão e a API no cenário sintético. |
| `make challenge` | `RUN challenge` | Verifica a demo e dispara uma comparação com empate esperado. Execute `make demo` antes. |
| `make smoke-failures` | `RUN failures` | Simula falha transitória e persistente. A falha persistente é esperada e deve gerar alerta. |
| `make smoke-rollback` | No contêiner, `CHECK_ROLLBACK=1 uv run --locked pytest -q tests/integration` | Executa os testes de integração de publicação e rollback. No host, usa `docker compose run --rm --no-deps -e CHECK_ROLLBACK=1 dev uv run --locked pytest -q tests/integration`. |
| `make test` | `DEV pytest -q` | Executa os testes padrão. Os testes de integração exigem a opção de rollback. |
| `make lint` | `DEV ruff check src tests scripts` e `DEV ruff format --check src tests scripts` | Verifica regras e formatação sem editar arquivos. |
| `make format` | `DEV ruff format src tests scripts` | Formata os arquivos Python nos diretórios indicados. |
| `make ci` | `make lint` e `make test` | Executa as verificações de código e os testes. |

## Exemplos

```sh
make run SOURCE=local
make verify SOURCE=local
make replay SOURCE=local
make ci
```

Os comandos de operação aguardam o término dos deployments. Um fluxo concluído pode registrar `SKIPPED_UNCHANGED` quando reaproveita o resultado. Para inspecionar a receita expandida sem executá-la, use `make -n NOME` no ambiente correspondente.

# Card Fraud MLOps — comandos de operação e desenvolvimento.
# Execute na raiz do projeto. Use "make help" para consultar as receitas.
# SOURCE=kaggle (padrão), local (data/creditcard.zip) ou demo (sintético).
# Exemplo: make run SOURCE=local
#
# No Dev Container, RUN e DEV usam uv diretamente. No host, usam Docker
# Compose para executar dentro dos serviços worker e dev, respectivamente.
# up, down e logs exigem Docker no host. Consulte docs/makefile.md.
SHELL := /bin/sh
.DEFAULT_GOAL := help
SOURCE ?= kaggle
ifeq ($(IN_DEV_CONTAINER),1)
RUN := uv run --locked python scripts/operate.py
DEV := uv run --locked
else
RUN := docker compose exec -T worker python scripts/operate.py
DEV := docker compose run --rm --no-deps dev uv run --locked
endif

.PHONY: help up down logs status data mlops run run-local demo challenge verify verify-demo report smoke-failures smoke-rollback replay test lint format ci
# Lista os comandos por finalidade. É também a ação padrão de make.
help:
	@printf '%s\n' \
	  'Card Fraud MLOps — comandos disponíveis' \
	  '' \
	  'Infraestrutura (host com Docker)' \
	  '  make up               Constrói imagens e inicia os serviços' \
	  '  make down             Encerra serviços e preserva volumes' \
	  '  make logs             Acompanha logs do worker e da API' \
	  '' \
	  'Operação (host ou Dev Container)' \
	  '  make status           Verifica serviços e mostra URLs' \
	  '  make data             Executa a pipeline de dados' \
	  '  make mlops            Executa a pipeline de modelos' \
	  '  make run              Executa dados e MLOps' \
	  '  make run-local        Executa com o ZIP local' \
	  '  make replay           Reconstrói dados e executa MLOps' \
	  '  make report           Mostra auditoria e métricas' \
	  '  make verify           Confere fila e API do campeão' \
	  '' \
	  'Demonstração e resiliência' \
	  '  make demo             Executa o cenário sintético' \
	  '  make verify-demo      Verifica o campeão sintético' \
	  '  make challenge        Testa a rejeição de candidato sem melhoria' \
	  '  make smoke-failures   Simula falhas transitória e persistente' \
	  '  make smoke-rollback   Testa rollback e recuperação no banco' \
	  '' \
	  'Desenvolvimento' \
	  '  make test             Executa pytest' \
	  '  make lint             Verifica regras e formatação com Ruff' \
	  '  make format           Formata arquivos Python com Ruff' \
	  '  make ci               Executa lint e test' \
	  '' \
	  'SOURCE=kaggle (padrão), local ou demo. Exemplo: make run SOURCE=local' \
	  'Para ver a receita expandida: make -n run'
ifeq ($(IN_DEV_CONTAINER),1)
up down logs:
	@echo "Use the host terminal to manage Docker Compose: make $@" >&2; exit 2
else
# Constrói o ambiente dev e aguarda o worker saudável.
up:
	docker compose --profile dev build dev
	docker compose up --build -d --wait worker
# Remove os contêineres e a rede, preservando os volumes nomeados.
down:
	docker compose --profile dev down
# Acompanha os últimos 100 registros e os novos eventos.
logs:
	docker compose logs --tail 100 -f worker api
endif
# Encaminha a ação ao script de operação e aguarda o deployment quando aplicável.
# status verifica serviços; data publica dados; mlops compara modelos;
# run encadeia as pipelines; report consulta auditoria; verify confere API e fila.
status data mlops run report verify:
	$(RUN) $@ --source $(SOURCE)
# Executa dados e modelos no espaço sintético.
demo:
	$(RUN) run --source demo
# Confere a API e a fila do cenário sintético.
verify-demo:
	$(RUN) verify --source demo
# Exige a demo pronta e verifica a rejeição de um candidato empatado.
challenge:
	$(RUN) challenge
# Executa a pipeline integrada com data/creditcard.zip.
run-local:
	$(RUN) run --source local
# Força a reconstrução dos dados e reconcilia os resultados.
replay:
	$(RUN) run --source $(SOURCE) --refresh
# Executa os testes de integração com CHECK_ROLLBACK habilitado.
smoke-rollback:
ifeq ($(IN_DEV_CONTAINER),1)
	CHECK_ROLLBACK=1 uv run --locked pytest -q tests/integration
else
	docker compose run --rm --no-deps -e CHECK_ROLLBACK=1 dev uv run --locked pytest -q tests/integration
endif
# Simula recuperação após retry e falha persistente com alerta.
smoke-failures:
	$(RUN) failures
# Executa os testes padrão; integração requer CHECK_ROLLBACK.
test:
	$(DEV) pytest -q
# Verifica regras e formatação sem alterar arquivos.
lint:
	$(DEV) ruff check src tests scripts
	$(DEV) ruff format --check src tests scripts
# Aplica a formatação do Ruff aos arquivos Python.
format:
	$(DEV) ruff format src tests scripts
# Executa lint e test como dependências.
ci: lint test

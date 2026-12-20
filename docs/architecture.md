# Arquitetura e decisões de engenharia

## Escopo e componentes

Uma pessoa, execução em notebook com Docker, processamento em lote e inferência local. A demonstração precisa funcionar com CPU. A arquitetura medalhão organiza o estado dos dados. A arquitetura hexagonal organiza as dependências do código, permitindo substituir a origem e testar a lógica fora do orquestrador.

| Componente | Responsabilidade e justificativa | Limitação assumida |
|---|---|---|
| Prefect 3 | Agenda, dependências, mapeamento de tarefas, tentativas e UI. Permite transformar funções Python testáveis em tarefas observáveis. | O ambiente local depende do host ligado. O mesmo fluxo aceita disparo manual. |
| MLflow 3 | Experimentos, assinatura, artefatos, registro e consulta do campeão. O Prefect controla a ordem e a política de promoção. | Atribuir um alias e carregar o modelo no servidor são ações distintas. |
| PostgreSQL 16 | Um serviço, bancos e usuários separados para Prefect, MLflow e aplicação. Chaves únicas e transações protegem a publicação. | Ponto único de falha local. Reinício testa persistência, não recuperação de desastre. |
| Volume Docker e Parquet | Bronze preserva CSV. Silver e Gold usam Parquet tipado, adequado ao tamanho e às leituras analíticas. MLflow serve seus artefatos por HTTP em outro volume. | Volume compartilhado local. Distribuição entre máquinas exigiria armazenamento comum, por exemplo S3. |
| Python 3.12, uv, pytest e Ruff | Mesmo pacote para worker, testes e API. Lockfile e imagens fixadas após um teste de compatibilidade. | Testar o alvo de produção e o Dev Container para detectar dependências instaladas só em desenvolvimento. |
| FastAPI | Contrato explícito, validação de 29 campos e resposta com versão do modelo. | Os atributos PCA já vêm calculados. A API recebe vetores compatíveis com a base. |

### Topologia prevista

```mermaid
flowchart LR
    P["Prefect server"] --> D["Provisionar pool e deployment"]
    D --> W["Worker · pool process"]
    W --> S["Volume de dados"]
    W --> DB[("PostgreSQL · auditoria")]
    W --> M["MLflow Tracking e Registry"]
    M --> MA["Volume de artefatos"]
    M --> MD[("PostgreSQL · mlflow")]
    P --> PD[("PostgreSQL · prefect")]
    M --> A["FastAPI"]
    A --> C["Cliente de demonstração"]
```

Compose cria os bancos, aguarda healthchecks e executa migrações, registro do pool e deployment de forma idempotente. Worker e API de pontuação usam o código empacotado na imagem. O servidor Prefect coordena o fluxo. A API inicia com liveness ativo e readiness explícito até existir um modelo aprovado. O fluxo pode publicar o primeiro modelo independentemente do estado da API. Prever portas locais configuráveis, por exemplo 4260 para Prefect, 5060 para MLflow e 8060 para FastAPI. Apenas essas interfaces ficam disponíveis em loopback.

## Pacotes previstos

```text
src/card_fraud/
  domain/           contracts.py, metrics.py, promotion.py
  application/      ports.py, ingest.py, prepare.py, train.py, publish.py
  adapters/         kaggle.py, parquet.py, postgres.py, mlflow.py
  orchestration/    flows.py, tasks.py, callbacks.py
  serving/          api.py, model_loader.py
  settings.py
sql/migrations/     tabelas de controle, índices, restrições e permissões
tests/              unit/, contract/, integration/, e2e/, fixtures/
scripts/            profile_source.py, deploy.py, verify.py
notebooks/          exploração e consumo de artefatos publicados
docs/               arquitetura, contratos, testes, relatório e pitch
.devcontainer/      configuração do editor e ambiente de desenvolvimento
.github/workflows/  integração contínua
Dockerfile  compose.yaml  Makefile  pyproject.toml  uv.lock
```

- **Domínio** define contratos de entrada e saída, métricas e política de promoção. As funções recebem valores e retornam decisões com motivo.
- **Aplicação** organiza os casos de uso. Portas pequenas como `Source.fetch`, `DatasetStore.publish` e `ModelRegistry.promote` isolam efeitos externos. Implementar as portas conforme as necessidades dos casos de uso.
- **Adaptadores** traduzem formatos, gravam artefatos e lidam com HTTP e SQL. O modo de demonstração substitui a origem e usa um namespace próprio.
- **Orquestração** monta dependências, paraleliza e registra estados. As tarefas trocam referências e contagens. A transformação deve poder ser chamada por um teste sem Prefect.
- **Serving** carrega o pipeline treinado com seu pré-processamento. O notebook lê os resultados persistidos. Nenhum passo essencial exige execução manual de células.

## Sequência operacional

1. O deployment diário `card-fraud-batch` às 07h de Brasília (`0 7 * * *`, `America/Sao_Paulo`) verifica a versão configurada e o manifesto. Para o dataset estático, uma nova execução sem mudança termina com `SKIPPED_UNCHANGED` no registro da aplicação e estado Completed no Prefect. Uma versão de fonte, contrato, código ou configuração nova invalida apenas as etapas dependentes. Incluir disparo manual com o mesmo fluxo. Demonstrar também um disparo automático real com agenda de teste curta e restaurar a agenda diária.
2. `ingest → validate → build_features` prepara os conjuntos. Validar a existência e integridade dos artefatos antes de reutilizá-los. Um arquivo ausente exige recuperação da etapa correspondente.
3. Mapear o treinamento por configuração com limite inicial de dois concorrentes e um thread por estimador. O baseline e os candidatos usam a mesma divisão temporal. Um filho com falha impede a decisão sobre o lote incompleto.
4. A avaliação reúne apenas métricas de validação e referências a artefatos. A política decide promover ou rejeitar. O teste final é executado só para uma especificação congelada. A API deve informar o modelo efetivamente carregado.
5. A fila simulada grava posição e score por transação e versão. Cruzar com rótulos apenas na avaliação. O painel mínimo é um resumo consultável por SQL e uma tabela de métricas por execução. Notebook e gráficos entram depois dos testes essenciais.

## Consistência e recuperação

| Objeto | Identidade estável | Tratamento de replay |
|---|---|---|
| Fonte | `dataset_id`, versão e digest do CSV | Validar em área temporária, promover arquivo completo e registrar manifesto. Detectar mudanças inesperadas da mesma versão. |
| Silver e Gold | Digest da entrada, versão do contrato e configuração da transformação | Escrever em área isolada, validar contagens e publicar ponteiro no banco por transação. Leitores só usam versões confirmadas. |
| Treino | Digest Gold, algoritmo, parâmetros, seed, código e lockfile | Reutilizar resultado confirmado. Uma restrição única reserva a chave. Distinguir tentativa operacional de treino lógico. |
| Registro | Nome do modelo, chave de treino e URI do artefato | Sob lock por modelo, procurar versão pela origem antes de criar. Registrar intenção e reconciliar alias e versão após interrupção. |
| Fila | `dataset_id, model_version, policy_version, transaction_id` | Substituir o conjunto do lote e da política em uma transação, com verificação de cardinalidade. |
| Auditoria | ID de flow e tentativa | Preservar tentativas inclusive em replays. Conferir separadamente a cardinalidade de negócio. |

O PostgreSQL e o MLflow não compartilham uma transação. Registrar a intenção de promoção, guardar o alias anterior, criar ou localizar a versão, validar o artefato, atualizar o alias, recarregar e testar a API. Confirmar a publicação no banco somente depois do teste. Em falha, restaurar o alias anterior quando aplicável, manter o modelo anterior em memória e reconciliar antes de nova promoção. Simular queda entre o registro e a confirmação para provar que não se cria outra versão. Uma execução interrompida precisa de mecanismo de retomada de reservas sob lock.

## Operação e segurança

- Timeouts de conexão e leitura configuráveis. Repetir apenas timeout, falha transitória de conexão, HTTP 429 ou 5xx, com até três novas tentativas e espera exponencial limitada. Respeitar Retry-After dentro do orçamento. Contrato inválido, acesso negado e checksum divergente falham imediatamente.
- Logs JSON em UTC com `flow_run_id`, `dataset_id`, etapa, tentativa, duração, contagens, código de decisão e `mlflow_run_id`. Callback final com alerta simulado. Usar o mesmo ID para navegar entre Prefect, MLflow e auditoria.
- O download público deve funcionar sem segredo. Se houver autenticação, injetar credenciais localmente com Secret Block ou segredo montado. Não emitir headers, URLs assinadas, linhas da base ou vetores de inferência em logs e prints.
- Isolar ambientes `demo` e `real` por caminho, experimentos, registro, chaves e instância de inferência. A API de demonstração fica restrita à rede interna do Compose. A simulação não pode mover o campeão real. O CI usa amostras sintéticas versionadas, volumes efêmeros e nenhum segredo externo.

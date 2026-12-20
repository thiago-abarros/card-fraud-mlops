# Critérios de aceite e reprodução

A única execução concluída é a [verificação do arquivo de origem](../README.md). Esta página especifica o que implementar, testar e capturar. Os comandos de operação a seguir são contratos planejados para o Makefile.

## Como comprovar cada critério

| Requisito do trabalho | Implementação prevista | Teste e evidência de aceite |
|---|---|---|
| Execução automática | deployment agendado | E01 · A UI identifica a origem agendada e o worker executa o fluxo sem clique. Mostrar agenda diária restaurada após o teste. |
| Resiliência | retentativas e callback | E02 · Simular 503 seguido de 200 e depois falha persistente. Mostrar sucesso no segundo pedido, quatro tentativas no segundo cenário e alerta final. |
| Idempotência | identidades, locks e reconciliação | E03 · Comparar contagens, digest, versão e alias antes e depois do replay e da retomada. |
| Modularização | domínio, aplicação e adaptadores | E04 · Testar contratos, cortes temporais, ranking e promoção sem subir serviços. Mostrar CI e estrutura do código. |
| Persistência | PostgreSQL, volumes e artefatos MLflow | E05 · Reiniciar o Compose com os volumes preservados e recuperar a mesma fila e previsão. |
| Observabilidade | logs UTC e IDs correlacionados | E06 · Partir de um ID no Prefect e localizar o registro SQL, a execução MLflow e a versão servida. |
| Docker e execução a partir do repositório | Compose e imagens fixadas | E07 · Mostrar clone limpo, `docker compose up`, saúde dos serviços e execução de ponta a ponta. |
| Medalhão, tema 4.2 | Bronze, Silver e Gold | E08 · Conferir manifesto, quarentena, agregados horários, contagens e separação temporal. |
| ML completo, tema 4.3 | comparação, tracking, registro e serviço | E09 · Exibir experimentos e decisão, conferir `@champion` e comparar uma previsão com o lote. Mostrar os dois caminhos da política em ambiente controlado. |

Os dois temas são escolhas de projeto. A rubrica distribui **30 pontos para o pipeline, 10 para a documentação e 10 para o pitch**. Registrar o problema, arquitetura, justificativas, reprodução do zero e decisões no repositório. Incluir vídeo de 5 a 10 minutos com demonstração funcional e instruções de acesso. Conferir os três entregáveis antes de postar o link na plataforma da disciplina.

## Percurso previsto para o avaliador

1. Usar uma máquina com Git e Docker Compose v2. Clonar como descrito no README. A inicialização padrão deve funcionar com `docker compose up`, sem make ou Python local. Em segundo plano, usar `docker compose up --build -d` e `docker compose ps -a`. Serviços de inicialização devem sair com código 0. A API pode aguardar o modelo.
2. Abrir Prefect em `http://localhost:4260`, MLflow em `http://localhost:5060` e a documentação da API em `http://localhost:8060/docs`. Conferir pool, worker, deployment e agenda. Registrar portas efetivas em `make status`.
3. Executar `make demo` para o fluxo sintético determinístico com saída isolada. Usar `make verify-demo` para comprovar promoção, rejeição e previsões da demonstração sem alterar o registro real.
4. Executar `make run` para disparar a coleta real e aguardar o resultado. Se a rede bloquear a fonte, usar o ZIP do guia de diagnóstico e `make run-local` com validação de hash. Comparar os totais da camada Gold e abrir os experimentos. Verificar decisão e justificativa.
5. Usar `make verify` para confrontar auditoria, versão, score e fila do campeão real. Na primeira rejeição sem campeão, comprovar resposta 503 e motivo registrado. O comando deve informar esse estado explicitamente.
6. Repetir `make run` com a mesma entrada. Usar `make replay` para exercitar também o reprocessamento forçado com a mesma identidade. Executar `make smoke-failures` em modo isolado e conferir E02 e E03.
7. Parar com `docker compose down`, subir novamente e conferir E05. Não remover os volumes neste teste. Para validar um clone novo usar outro nome de projeto Compose e volumes próprios.

No Dev Container, `make test` e `make lint` usam uv, incluindo `uv sync --locked`, pytest e Ruff. Os comandos de operação do fluxo devem chamar as APIs internas pela rede Compose e ter versões equivalentes no host. Reservar o ciclo de vida do Docker ao terminal do host. Testar ambos os contextos e explicitar no `make help` onde cada alvo funciona.

## Testes de regressão e falhas

| Injeção ou entrada | Resultado esperado |
|---|---|
| 403, ZIP truncado, esquema inválido, valor negativo, NaN ou classe desconhecida | Falhar sem repetição automática de erros permanentes. Identificar o motivo e preservar a publicação anterior. |
| 86.399, 86.400, 129.599 e 129.600 segundos | Janelas treino, validação, validação e teste, respectivamente. Verificar exclusão de alvo, tempo e ID do vetor. |
| 1.000 itens, 10 fraudes e 3 fraudes no top 5 | Precisão de 60% e recall de 30%. Empate resolvido pelo ID. Sem positivos ou K zero interrompe a avaliação. |
| Dois fluxos para o mesmo arquivo e parâmetros | Uma versão lógica de cada camada e treino. Mesmo conjunto de IDs na fila. Duas tentativas visíveis na auditoria. |
| Queda após gravar Parquet e antes do commit | Leitores preservam a referência anterior. A retomada valida ou descarta o artefato incompleto. |
| Um treino falha ou MLflow fica indisponível | Fluxo falha sem promover lote parcial. Retomada reusa etapas confirmadas. |
| Queda após criar versão ou trocar alias | Reconciliar intenção com registro, sem nova versão para a mesma origem. Verificar recuperação do alias anterior se a recarga falhar. |
| Candidato inferior, melhor ou incompatível | Respectivamente preservar, promover ou bloquear com motivo. Testar que o ambiente de demonstração não altera o real. |
| API sem modelo, vetor incompleto, vetor válido | Retornar 503, 422 e 200 respectivamente. No sucesso conferir versão e score com tolerância absoluta de 0,000001. |

**Registro de evidências** — para E01 a E09, anotar commit, configuração, dados reais ou sintéticos, comando, resultado esperado e observado e identificação da execução. No relatório simples em PDF, usar prints reais e legíveis da UI ou do terminal em execução, ocultando segredos. Distinguir experimentos simulados do teste reservado. O relatório complementa o README e o vídeo.

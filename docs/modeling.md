# Contratos de dados e protocolo de avaliação

## O que já foi medido

O [perfil reproduzível](source-profile.json) vem da versão 3 da base [Credit Card Fraud Detection](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud). `Time` representa segundos desde a primeira transação. A origem não informa um horário civil de início. As janelas são relativas à primeira linha.

| Uso | Segundos, início incluído e fim excluído | Transações | Fraudes | Fraudes (%) | Revisões a 0,5% |
|---|---|---:|---:|---:|---:|
| Treino | [0, 86.400) | 144.786 | 281 | 0,1941 | — |
| Validação | [86.400, 129.600) | 47.445 | 96 | 0,2023 | 237 |
| Teste reservado | [129.600, 172.800) | 92.576 | 115 | 0,1242 | 462 |

A contagem inicial encontrou **1.081 ocorrências adicionais de linhas idênticas**. A base não traz ID de transação. Excluir automaticamente duas linhas iguais poderia eliminar compras distintas. Vamos preservar a multiplicidade original e eliminar as duplicações causadas por reprocessamento. Também mediremos quantos vetores idênticos de atributos atravessam as janelas e a sensibilidade da avaliação a essas repetições.

## Contratos a implementar

| Produto | Granularidade e campos | Condição de publicação |
|---|---|---|
| Bronze | CSV original imutável e manifesto com fonte, versão, SHA-256, tamanho, horário UTC e ID da execução | ZIP legível, entrada esperada, digest e cabeçalho da versão aprovada. Validar antes de publicar. |
| Silver | Uma linha por `transaction_id`, derivado do hash do CSV e da posição original do registro. `elapsed_seconds` inteiro, `v1` a `v28` finitos, `amount` decimal não negativo, `is_fraud` binário | Tipar, normalizar nomes e deduplicar por identidade técnica. Uma segunda ocorrência da mesma chave com conteúdo divergente interrompe a carga. |
| Quarentena | Registro de origem, referência ao lote e código de rejeição, sem expor o vetor nos logs | Lidas = válidas + rejeitadas na primeira leitura de cada lote. Para a fonte fixa, qualquer rejeição impede atualizar a Silver vigente. |
| Gold de ML | Atributos por ID e janela, rótulos em tabela separada, manifesto com versão e colunas em ordem | Mesmos IDs entre atributos e rótulos, janelas disjuntas, uma linha por ID. Bloquear `Time`, ID e alvo na matriz de treino. |
| Gold analítica | Por lote e hora relativa, volume, montante total, fraudes e taxa observada | Reconciliar totais com Silver. Os agregados usam rótulos e servem exclusivamente para análise retrospectiva. |
| Fila simulada | Lote, versão do modelo, ID, posição e score. Rótulos associados somente após fixar o ranking | Exatamente K IDs únicos, em ordem decrescente de score e crescente de ID no desempate. |

Em cada camada manter manifesto e versão anterior até a confirmação da nova. O [plano de recuperação](architecture.md) define as chaves e os pontos de retomada.

## Experimento proposto

1. Fixar código, versão dos dados, configuração, ambiente e seed 42. Separar por tempo antes de ajustar qualquer transformação. Testar os instantes nos dois limites. Nenhuma etapa de seleção recebe o conjunto de teste.
2. Treinar `DummyClassifier(strategy="prior")` como referência, regressão logística com pesos balanceados e padronização, e `HistGradientBoostingClassifier` com pesos balanceados e parada antecipada desativada. Empacotar o pré-processamento no pipeline de cada estimador. Aplicar `log1p` ao valor antes da padronização na regressão. Ajustar somente no treino.
3. Registrar no MLflow um experimento com uma execução por configuração. Incluir hash Gold, limites temporais, commit, lockfile, parâmetros, versão da política, ID do fluxo, assinatura, artefato carregável, curva precisão-revocação e contagens. Separar métricas por janela.
4. Selecionar na validação pela maior precisão média (`average_precision_score`, AP). Em empate, preferir maior recall no orçamento e depois o modelo mais simples. A referência constante tem AP igual à prevalência e não participa da promoção.
5. Aplicar o critério abaixo. Registrar o vencedor aprovado e atribuir `@champion`. Congelar o modelo e a política antes de abrir o teste. Gerar a fila final com os scores do mesmo artefato servido pela API. Registrar o resultado do teste uma vez por especificação congelada, sem usá-lo para ajustar o experimento.

### Orçamento e critério de promoção

`K = floor(0,005 × N)`. Calcular com aritmética inteira para a razão 5/1.000. `Precision@K = fraudes nas K primeiras / K`. `Recall@K = fraudes nas K primeiras / total de fraudes da janela`. Se K for zero, faltar uma classe ou houver scores inválidos, bloquear a promoção e sinalizar avaliação inválida.

**Meta inicial proposta** para a validação real, sujeita a revisão documentada antes do primeiro treino. Exigir AP acima da referência, recall de pelo menos 60% (58 das 96 fraudes nas 237 revisões), artefato recarregável e assinatura válida. Se houver campeão compatível, avaliá-lo na mesma validação e exigir AP e recall sem regressão, com melhoria estrita em pelo menos uma métrica. Em contrato incompatível, suspender a troca automática. Registrar comparações e motivos.

Rejeição por desempenho é uma decisão válida do fluxo. Falha de dado, de treino ou de infraestrutura gera estado de falha. Se nenhum candidato for aprovado, preservar o campeão anterior ou manter a API indisponível para pontuação caso seja a primeira execução. Usar cenários sintéticos separados para testar aprovação e rejeição. Não há métricas de modelos medidas nesta fase.

## Consumo e limites

`POST /predict` aceitará somente `amount` e `v1` a `v28`. Retornará score de ordenação e versão carregada. Um score individual não determina a entrada no top K e não representa probabilidade calibrada. Usar exemplos sintéticos nos testes da API. Conferir equivalência entre lote e serviço com tolerância numérica registrada.

O relatório apresentará fraudes encontradas, fraudes perdidas e revisões sem fraude, comparando com uma fila aleatória de mesmo orçamento em expectativa. Os dois dias de dados não permitem estimar sazonalidade, estabilidade de longo prazo ou retorno financeiro. A PCA foi realizada antes da disponibilização da base e seu ajuste não pode ser auditado aqui. A simulação pressupõe disponibilidade dos rótulos históricos e não contempla atrasos de confirmação de fraude.

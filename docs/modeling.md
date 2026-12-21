# Protocolo de modelagem e resultados

## Referências do Kaggle

O [Credit Card Fraud Detection da ULB](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud) é um dataset público. A página recomenda avaliar a curva precisão-revocação devido ao forte desbalanceamento. Os notebooks associados não constituem um leaderboard oficial. Eles oferecem pontos de partida para experimentos comparáveis.

| Referência pública | Aplicação neste projeto |
|---|---|
| [Janio Bachmann, tratamento de classes desbalanceadas](https://www.kaggle.com/code/janiobachmann/credit-fraud-dealing-with-imbalanced-datasets) | Investigar a classe minoritária e evitar reamostragem antes da separação. Usamos pesos e preservamos a prevalência observada na validação e no teste. |
| [Pritam Paul, Random Forest](https://www.kaggle.com/code/pritampaul360/credit-card-fraud-detection-random-forest) | Comparar árvores independentes com amostras bootstrap e pesos por árvore. |
| [Gabriel Preda, XGBoost](https://www.kaggle.com/code/gpreda/credit-card-fraud-detection-using-xgboost) | Avaliar boosting de árvores em CPU em condições idênticas às dos outros candidatos. |
| [Primeiro colocado do IEEE-CIS](https://www.kaggle.com/c/ieee-fraud-detection/discussion/111257) e [segundo colocado](https://www.kaggle.com/c/ieee-fraud-detection/discussion/111554) | A competição utilizou outra base. Estudamos a validação de atributos, o uso de boosting e a combinação de rankings. Preservamos a comparação por modelo para tornar a promoção auditável. Identificadores de clientes e atributos específicos da competição não existem na ULB. |

## Dados e prevenção de vazamento

O [perfil medido](source-profile.json) contém 284.807 transações, 492 fraudes e 1.081 ocorrências adicionais de linhas idênticas. Como não existe um ID natural de compra, preservamos essas repetições. O identificador técnico combina hash do arquivo e posição da linha. Uma carga repetida conserva os mesmos IDs.

| Uso | Segundos desde o início, fim excluído | Linhas | Fraudes | Capacidade |
|---|---|---:|---:|---:|
| Treino | [0, 86.400) | 144.786 | 281 | — |
| Validação | [86.400, 129.600) | 47.445 | 96 | 237 |
| Teste reservado | [129.600, 172.800) | 92.576 | 115 | 462 |

`Time` controla a janela. ID, tempo, alvo e indicadores retrospectivos não entram no modelo. Usamos `amount` e `v1` a `v28`, em ordem fixa. Toda transformação ajustável é aprendida apenas com o treino. A PCA já foi feita pelo fornecedor e seu ajuste original não pode ser inspecionado. A separação temporal evita misturar passado e futuro no treinamento, mas dois dias não permitem estimar sazonalidade ou desempenho atual.

## Candidatos e seleção

Os parâmetros completos ficam em [models.py](../src/card_fraud/mlops/models.py). A seed é 42. O orçamento é `K = floor(5 × N / 1.000)`. Ordenamos pelo score decrescente e depois pelo ID. A precisão em K divide acertos por K. O recall em K divide acertos pelo total de fraudes da janela.

| Estratégia | Tratamento | AP na validação | Fraudes no top 237 | Recall |
|---|---|---:|---:|---:|
| Referência constante | Prevalência do treino, fora da disputa | 0,0020 | 0 | 0,00% |
| Regressão logística | `log1p` do valor, padronização, pesos balanceados | 0,8040 | 81 | 84,38% |
| Random Forest | 96 árvores, amostra de 35%, pesos por bootstrap | 0,7908 | 84 | 87,50% |
| **XGBoost** | 120 árvores, histogramas, peso positivo igual à raiz da razão entre classes do treino | **0,8059** | **85** | **88,54%** |

A métrica principal é Average Precision do scikit-learn. A AP resume a precisão pelos incrementos de recall. Em empate prevalecem recall em K e depois simplicidade. A [política](../src/card_fraud/mlops/policy.py) exige AP acima da referência e recall mínimo de 60% na validação. Um campeão existente é reavaliado na mesma janela. Exigimos melhoria estrita em pelo menos uma das duas métricas e nenhuma regressão na outra. Empate completo preserva a versão atual.

## Resultado no teste

Após congelar a escolha, o XGBoost alcançou **AP de 0,7740**, precisão de **20,35%** e recall de **81,74%**. Em 462 revisões encontramos 94 fraudes e 368 transações legítimas. Ficaram de fora 21 fraudes. Uma fila aleatória do mesmo tamanho encontraria cerca de 0,57 fraude em expectativa. A referência constante desempata por ID, por isso sua contagem não representa essa expectativa.

Medimos 805 assinaturas de atributos que aparecem em mais de uma janela. Ao excluir do teste os vetores já vistos no treino ou na validação, restaram 90.966 transações. A AP foi 0,7741 e o recall continuou em 81,74% com orçamento proporcional. Essa análise de sensibilidade não participou da seleção.

A API devolve um score de ordenação. Os pesos de classe influenciam a saída e a probabilidade não foi calibrada. O corte depende das demais transações do lote. Os resultados são retrospectivos e não estimam retorno financeiro ou segurança de decisões automatizadas.

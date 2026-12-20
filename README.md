# Card Fraud MLOps

**Quantas fraudes conseguimos identificar se a equipe só puder revisar 5 em cada 1.000 transações?**

O projeto final de Orquestração de Workflows vai transformar transações históricas de cartão em uma fila de revisão priorizada. A proposta combina **arquitetura medalhão**, para explicar e reproduzir os dados, com **um pipeline completo de aprendizado de máquina**, do treino à inferência via API. A capacidade de revisão de 0,5% é uma hipótese didática configurável.

**Estado atual — planejamento e diagnóstico da fonte.** A verificação do arquivo já funciona. O pipeline, a API, as evidências de execução e o vídeo são entregas das próximas etapas.

[Arquitetura](docs/architecture.md) · [Dados e modelagem](docs/modeling.md) · [Testes e avaliação](docs/acceptance.md) · [Roteiro do pitch](docs/pitch.md)

## Por que esse problema?

Na versão analisada, apenas 492 das 284.807 transações estão marcadas como fraude. Um classificador que sempre respondesse “legítima” acertaria 99,83% dos casos e deixaria passar todas as fraudes. Vamos medir a capacidade de ordenação e mostrar quantos casos chegam à equipe com a capacidade de revisão simulada. No teste reservado, esse limite corresponde a **462 revisões para 92.576 transações**, com 115 fraudes no conjunto completo de teste.

O resultado será uma simulação retrospectiva de apoio à revisão humana. A amostra cobre dois dias de 2013 e a maioria dos atributos foi anonimizada por PCA. As inferências do laboratório não justificam bloqueios reais nem estimativas de desempenho atual. [Descrição da base pela ULB](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud)

## O que já pode ser reproduzido

Use Git, curl e Python 3.11 ou superior. A verificação usa a biblioteca padrão, lê o ZIP localmente e imprime apenas estatísticas. A URL pública funcionou sem login no teste inicial.

```sh
git clone https://github.com/thiago-abarros/card-fraud-mlops.git
cd card-fraud-mlops
mkdir -p data
curl -fL --retry 3 'https://www.kaggle.com/api/v1/datasets/download/mlg-ulb/creditcardfraud?datasetVersionNumber=3' -o data/creditcard.zip
python3 scripts/profile_source.py data/creditcard.zip
```

Compare com o [resultado de referência](docs/source-profile.json). Se o Kaggle pedir autenticação, baixe a versão 3 manualmente pela página do conjunto e salve o ZIP no mesmo caminho. Se tamanho ou SHA-256 divergirem, inspecione a versão e registre a mudança antes de alterar a referência.

## Solução planejada

```mermaid
flowchart TD
    A["Kaggle · arquivo versionado"] --> B["Bronze · original e manifesto"]
    B --> C["Silver · contratos e quarentena"]
    C --> D["Gold · atributos, rótulos e cortes temporais"]
    D --> E["Prefect · treinos em paralelo"]
    E --> F["MLflow · métricas e artefatos"]
    F --> G{"Aprovar em validação?"}
    G -->|Sim| H["Registry · versão e alias champion"]
    G -->|Não| I["Registrar motivo e preservar versão ativa"]
    H --> J["FastAPI · score e versão"]
    H --> K["Avaliação final e fila simulada"]
```

O Prefect coordenará todas as etapas. O PostgreSQL manterá metadados, auditoria e resultados. O Docker Compose deverá subir a solução de um clone limpo. A execução offline com dados sintéticos permitirá demonstrar o fluxo mesmo se a fonte estiver fora do ar. O experimento principal utilizará a base real.

## Marcos de entrega

| Critério oficial | Pontos | Prova de conclusão |
|---|---:|---|
| Pipeline funcionando | 30 | Clone novo, execução automática, falha recuperável, replay sem duplicação e previsão verificável |
| Documentação | 10 | Guia executado por outra pessoa, diagrama, justificativas e instruções de acesso ao vídeo |
| Pitch | 10 | Gravação de 5 a 10 minutos com demonstração e decisões técnicas |

**Vídeo previsto para a etapa final.** Publicar aqui o link e as instruções de acesso depois da gravação e do teste em janela anônima. [Roteiro de 7min30](docs/pitch.md)

## Fonte e atribuição

*Credit Card Fraud Detection*, Machine Learning Group da Université Libre de Bruxelles e Worldline, versão 3, distribuída pelo [Kaggle](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud). O [catálogo](https://www.kaggle.com/api/v1/datasets/view/mlg-ulb/creditcardfraud) informa “Database: Open Database, Contents: Database Contents”. Os dados brutos ficam fora do Git. A análise inicial consta apenas de contagens e verificações de integridade.

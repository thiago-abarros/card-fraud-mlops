# Roteiro do pitch · 7min30

Objetivo da demonstração — seguir uma transação do lote até a fila de revisão e explicar por que a versão que a pontuou é confiável dentro dos limites do laboratório.

| Tempo | Na tela | O que explicar |
|---|---|---|
| 00:00–00:45 | Pergunta do README e perfil da fonte | Há 492 fraudes. Acurácia de 99,83% pode coexistir com zero detecções. Explicar o orçamento didático de cinco revisões em mil. |
| 00:45–01:30 | Diagrama e terminal | Mostrar serviços ativos e iniciar uma execução real do fluxo com amostra controlada, identificada como sintética. Explicar a função de Prefect, MLflow, PostgreSQL e API. |
| 01:30–02:35 | Prefect e manifesto | Seguir a execução em andamento e a agenda. Demonstrar Bronze, Silver e Gold. Explicar identidade estável e o tratamento das linhas iguais. |
| 02:35–03:45 | MLflow | Abrir as execuções comparáveis do lote real previamente concluído. Mostrar separação temporal, AP, recall com orçamento e artefatos. Distinguir o ID real do sintético. |
| 03:45–04:55 | Registry e FastAPI | Mostrar a decisão e consultar a versão ativa. Enviar um vetor válido, comparar o score e explicar a diferença entre pontuação individual e fila do lote. |
| 04:55–06:05 | Terminal, Prefect e SQL | Repetir a entrada, mostrar as contagens antes e depois e abrir o log de uma falha transitória recuperada. Mostrar o campeão preservado após rejeição. |
| 06:05–07:00 | Gold e fila de revisão | Responder à pergunta inicial com resultados medidos. Quantificar fraudes encontradas, perdidas e revisões sem fraude. Indicar janela e origem. |
| 07:00–07:30 | README e comandos | Destacar duas decisões, limites da base histórica, como reproduzir e onde acessar a documentação. |

Os IDs das [evidências](acceptance.md) permitem localizar as execuções exibidas. Se o modelo real for rejeitado, o vídeo explicará o motivo e identificará separadamente a simulação de promoção.

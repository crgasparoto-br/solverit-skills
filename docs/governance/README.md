# Baseline local do Solverskills

Recorte parcial da [issue #3](https://github.com/crgasparoto-br/solverskills/issues/3), revisão 3.
O relatório congela o tamanho em bytes de dois documentos do próprio repositório em B0
(antes da #17), B1 (após a #17) e G0 (antes desta intervenção). Os três pontos permanecem
distintos. Tamanhos iguais não comprovam ganho, custo da sessão ou desempenho.

Com o histórico completo do Solverskills disponível no checkout, valide sem rede:

```sh
python scripts/verify_local_baseline.py
```

O comando verifica commits, árvores, blobs, tamanhos e ausência de dupla contagem.
Se um objeto Git não estiver disponível, a validação falha; não troca o checkpoint.
O leitor aceita somente o esquema v3, limita o relatório a 16 KiB e cada blob
projetado a 1 MiB.
Esta atualização da política do coletor nativo inclui a suíte do leitor somente
quando o HEAD material contém esse arquivo como blob Git regular; o JUnit precisa
registrar a suíte aprovada nominalmente. A PR que introduz a política ainda usa a
versão presente na base confiável até que esta atualização chegue à `main`.
O denominador de casos de teste continua desconhecido neste relatório. Isso não
é evidência de CI, sessão real, tempo de execução ou aceite da #3.

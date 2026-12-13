# Dossiê de reconciliação e baseline

Este diretório é a fonte versionada da issue [#3](https://github.com/crgasparoto-br/solverskills/issues/3).
O dossiê inventaria 49 issues de origem sem transferir aprovação histórica, preserva as duas
épicas e congela os checkpoints B0, B1 e G0 antes da intervenção.

## Arquivos

- [`source-snapshots.json`](source-snapshots.json) é o índice dos sete fragmentos
  `source-origins-01.json` a `source-origins-07.json` e contém as épicas #244/#212 e as issues
  destino #2/#3. Os fragmentos preservam corpos, comentários, obrigações e hashes das 49 origens.
  Seus hashes e contagens são conferidos antes de reconstruir o snapshot. Cada arquivo fica
  abaixo de 1 MiB para a API de conteúdo usada na revisão. O texto não confiável é Base64;
  a decodificação e os hashes do conteúdo original são verificados.
- [`obligation-matrix.json`](obligation-matrix.json): owner primário, estado administrativo,
  identidade, caminhos/blobs, testes, disposição e ausência de transferência de aceite.
- [`source-coverage.json`](source-coverage.json): índice de linhas dos corpos e comentários; trechos UNKNOWN exigem revisão semântica.
- [`baseline-checkpoints.json`](baseline-checkpoints.json): SHAs, árvores, runs, tentativas,
  jobs, artefatos e resumos de pytest de B0, B1 e G0.
- [`../../scripts/governance_baseline.py`](../../scripts/governance_baseline.py): captura
  somente leitura, verificação de integridade e controles contra duplicação ou coorte misturada.

## Política de prova

B0 é `5fda9e8a2dca0024976959dcd1089128460d46d1`, B1 é
`bb518ef9cd95ab10cd45138b38234c2a9742e7d8` e G0 é
`3d33ec49e9a9b0028831a535e22614575cbfb5a3`. Os runs são evidência original já executada;
a captura não os repete. A coorte histórica `skill@34cd305` e o run
`46415950120` permanecem referências separadas e nunca são comparadas automaticamente aos
commits do sucessor.

Ausência ou indisponibilidade é `UNKNOWN` com causa. Fixture, replay e operação original são
rotulados separadamente. A diferença de SHA, intervenção, workload ou ambiente impede
comparação automática. A captura é somente leitura e não aprova a issue, instala autoridade,
altera regras, publica workflow ou transfere parecer.

## Reexecução

A captura inicial exige GitHub autenticado; o comando recusa sobrescrever um snapshot existente:

```bash
python scripts/governance_baseline.py --root . --capture
```

A validação offline dos arquivos congelados não consulta GitHub:

```bash
python scripts/governance_baseline.py --root . --check
```

Depois de uma recaptura, `captured_at`, hashes e diffs devem ser revisados como mudança material.
Um corpo de issue divergente exige nova disposição; o script não substitui silenciosamente uma
fonte alterada.


## Remediação e limites de evidência

A matriz schema 2 vincula as obrigações extraídas aos snapshots e owners. Referências
genéricas do owner não são provas de atendimento. O índice de cobertura inclui
todos os trechos não vazios, mesmo prosa fora de listas e comentários externos;
UNKNOWN indica revisão semântica pendente, não ausência de obrigação. Na origem
#245, as capacidades estreitas do relatório legado inspecionadas individualmente
indicam símbolos e blobs do código/teste na base, sem crédito de aceite ou alegação
de teste executado. A arquitetura #88 permanece descartada e os controles residuais
de escrita permanecem em análise. Os demais requisitos sem prova são UNKNOWN.

Os bytes das duas Skills e os limites efetivos são dados estáticos da árvore de
cada checkpoint, não tokens, latência ou custo de sessão. Digests dos artefatos
são metadados publicados pelo GitHub, não hashes recalculados do ZIP. Os resumos
de pytest preservados não equivalem à reconciliação do JUnit original. Não somar
casos, subtestes, tentativas do workflow ou tempos de natureza diferente.

Antes de entregar, reconsultar todas as 53 fontes sem alterar os snapshots:

```bash
python scripts/governance_baseline.py --root . --verify-origins
```

O read-back é leitura separada do validador offline; divergência exige disposição
explícita, não recaptura silenciosa. Permanecem pendentes a reconciliação semântica
dos trechos, prova discriminante residual, JUnit/logs originais e verificação das
três falhas locais relatadas na PR inicial. Nenhum teste local ou CI verde substitui
o parecer técnico do novo SHA e a atestação do operador.


### Reconciliação manual e read-back

`manual-obligations.json` vincula 58 trechos antes não extraídos a texto,
linha, hash da origem e owner. Abrange as cinco origens com extração vazia
(#305, #295, #125, #282 e #179) e complementos de #245 e #88.
Inclui sete âncoras em comentários históricos, com identificação e hash do comentário.
Treze registros têm referências estreitas a código/teste da base. Todas as
disposições permanecem UNKNOWN: referência inspecionada não equivale a
teste executado nem a aceite. Os 58 registros não encerram os demais trechos.

`source-readback.json` registra a conferência REST oficial de 53 fontes
(49 origens, duas épicas e dois destinos) e 102 comentários. Compara os corpos,
o estado e a data de atualização da issue, e o inventário e conteúdo dos
comentários. O validador vincula o registro ao snapshot; não simula a consulta
remota, não substitui `--verify-origins` e não comprova aceite semântico.

Os resumos de pytest de B0, B1 e G0 foram relidos nos jobs oficiais.
O dossiê guarda a linha do log, job, run, tentativa e identidade do material.
Não foram recalculados hashes dos logs nem inspecionados os XMLs JUnit.

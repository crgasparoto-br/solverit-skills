# Dossiê de reconciliação e baseline

Este diretório é a fonte versionada da issue [#3](https://github.com/crgasparoto-br/solverskills/issues/3).
O dossiê reconcilia 49 issues de origem sem transferir aprovação histórica, preserva as duas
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

Capturar novamente exige GitHub autenticado e é uma operação de atualização explícita:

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

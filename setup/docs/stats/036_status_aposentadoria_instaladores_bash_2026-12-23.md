# 036 — Aposentadoria dos instaladores Bash

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Base:** `dc0ca7fb05ab7def502160b7c6166ae1c403f479`.

## Decisão arquitetural

As sete fases de instalação do runner são implementadas em Python. Os antigos
pontos de entrada shell permanecem somente como stubs de compatibilidade em
seus caminhos históricos. Não foi criada uma pasta `legacy/`: manter os
caminhos evita quebrar chamadas antigas, enquanto o Git conserva o histórico
das implementações removidas.

## Alterações

- `src/06_oomd_tuning.sh` deixa de conter a implementação de instalação
  Bash. Agora falha explicitamente com exit code 2 tanto sem argumentos como
  com `--install`, orientando para `src/06_oomd_tuning.py`.
- `src/setup.py` valida somente fases `.py` e as executa exclusivamente
  com `sys.executable`; a dependência e o caminho de execução Bash foram
  removidos.
- `tests/test_runner.py` cobre as chamadas antigas da fase 06 e a rejeição
  de etapas shell pelo registry.
- O workflow verifica a sintaxe de todos os scripts Bash retidos, sem tratar
  nenhum deles como etapa instalável.
- SPEC, guia Python e índice documental atualizados.

## Bash preservado deliberadamente

- `src/dangerous/03_btrfs_swapfile.sh`: operação Btrfs perigosa, manual e
  isolada; ainda não migrada.
- `tools/15_io_weight_diagnostics.sh` e `tools/16_confirm-rofi-unit.sh`:
  diagnósticos independentes.
- `tools/rofi_test.sh`: diagnóstico legado mantido fora do runner.

Todos esses arquivos permanecem fora do registry. Nenhum script de ferramenta
foi movido ou removido nesta etapa.

## Validação e impacto no host

A suíte automatizada e a CI serão verificadas após a publicação deste commit.
Esta alteração é somente de código/documentação: não executa instaladores,
não chama Polkit/systemd, não altera drop-ins ou políticas e não exige
reinstalação. Não há coleta nem comando pendente no host; `NEXT.sh` deve
permanecer ausente.

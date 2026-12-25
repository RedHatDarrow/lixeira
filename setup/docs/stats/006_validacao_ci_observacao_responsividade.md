# Validação da implementação observacional de responsividade

**Data:** 24/12/2026  
**Commit de implementação:** 14d42b93283ee7d70e747efbe6aea988c0d0ff01  
**CI:** #224 — concluída com sucesso.

## Validação automatizada

A execução GitHub Actions #224
(https://github.com/RedHatDarrow/lixeira/actions/runs/51707217349)
aprovou:

- Python 3.12: 501 testes aprovados.
- Python 3.14: 501 testes aprovados.
- compileall: PASS.
- Sintaxe Bash: PASS.
- Checagem de NEXT.sh: ausência intencional durante a validação pré-host.

Os novos testes cobrem a allowlist de io.pressure, a distinção de estados
MISSING, deltas, resets e baseline, validação de duração/intervalo,
marcadores numéricos, amostragem periódica, interrupção antecipada, estados
de pré/pós-política, sanitização e gravação privada do relatório.

## Correções documentais

A janela de 300 segundos do coletor 016 foi validada no host e registrada
em 004. A referência pendente que permanecia em 8.66 e no item 18 da
especificação foi corrigida; o item 19 já registra a conclusão.

O registro 005 permanece inalterado como fotografia da preparação anterior
à CI. Este 006 registra a aprovação automatizada e mantém a distinção entre
validação de código e coleta real de dados. Nenhuma execução no host foi
realizada. NEXT.sh continua ausente até o commit isolado de handoff.

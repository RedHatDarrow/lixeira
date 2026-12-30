# Correção da CI #334 — regressão transient do guard app-scope

**Data:** 30/12/2026. **Branch:** `main`. **Base:** `ffcda9071ecb7d0ce203f0e046f363299d3b0c7b`. **CI:** execução `52700225262`.

## Falha

A CI #334 falhou nos dois runtimes antes da execução da suíte. O `compileall` apontou `IndentationError: expected an indented block after function definition` em `setup/tests/test_scope_dropin_probe.py`: a declaração do teste `test_transient_scope_guard_rejects_unexpected_fragment_path` ficou duplicada, e a primeira não tinha corpo.

## Correção

Foi removida a declaração duplicada. A fixture do scope transient também foi normalizada para representar uma única barra invertida literal em `\x2d`, correspondendo ao nome escapado esperado pelo matcher de unidades systemd. O teste mantém a validação de rejeição quando `UnitFileState=transient` mas `FragmentPath` não aponta para o fragmento esperado.

## Limites

Esta correção não muda a implementação de registro via `set-property --runtime`, a limpeza por device/inode, o catálogo, o código phase08 ou a política OOMD. `NEXT.sh` permanece ausente. A CI integral da árvore corrigida ainda precisa passar em Python 3.12 e 3.14 antes de novo handoff.

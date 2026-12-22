# Registro de andamento 059 — correção do import nos testes read-only da fase 08

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `07b98fc81d7105b00586b6a350ffa7a140afdea7`  
**CI inicial:** `50971440033` — falha em ambos os ambientes

## 1. Resultado da primeira CI

A compilação de fontes Python e as verificações de sintaxe Bash passaram. A suíte executou **232 testes** em Python 3.12 e 3.14. O teste do lock compartilhado/exclusivo passou, mas três testes de fluxo principal terminaram em erro:

- `test_catalogue_validation_does_not_create_state_or_lock_files`;
- `test_sync_dry_run_does_not_create_state_or_lock_files`;
- `test_sync_status_does_not_create_state_or_lock_files`.

A causa foi `NameError: name 'patch' is not defined` no harness de testes. A suíte usou `unittest.mock.patch` para substituir `sys.argv`, mas o import não havia sido incluído. Não houve falha na implementação de produção ou no mecanismo de lock.

## 2. Correção

Foi adicionado `from unittest.mock import patch` em `tests/test_phase08.py`. Nenhuma lógica de sincronização, catálogo, política ou filesystem foi alterada por esta correção.

## 3. Próxima validação

Reexecutar a matriz CI Python 3.12/3.14, incluindo compileall, os quatro testes read-only e os 232 testes completos. A refatoração só será considerada validada depois de ambos os jobs passarem.

**Estado:** import do harness corrigido; CI de confirmação pendente; nenhuma operação no host executada.

---

**Fim do registro 059.**

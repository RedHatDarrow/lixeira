# Registro de andamento 064 — restauração do módulo ausente na árvore publicada

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit com fixture corrigido:** `0a0b3b1b1aa2a45e56030d500ac06681823f4ef6`  
**CI:** `50974647916` — falha nos dois ambientes

## 1. Diagnóstico

A CI executou compileall com sucesso, mas a suíte terminou com `ModuleNotFoundError: No module named 'setup_core.identity_mutation'` ao importar `tests/test_identity_mutation.py`.

A inspeção da árvore Git atual confirmou que o novo teste e os documentos estavam presentes, mas `setup/src/setup_core/identity_mutation.py` estava ausente. A causa foi a montagem do commit de correção anterior: a árvore foi derivada da base anterior à inclusão do módulo, preservando o teste e os docs mas omitindo o módulo adicionado pelo commit f8b608e. A falha não deve ser interpretada como um defeito de import relativo ou do PYTHONPATH.

## 2. Correção

O blob original do módulo foi recuperado e verificado pelo SHA Git. Será incluído novamente em uma árvore baseada no HEAD atual, mantendo os demais arquivos e a correção explícita do fixture `chmod(0o644)`.

Nenhum outro módulo, teste ou configuração do host precisa ser alterado para essa correção. O módulo ainda não foi integrado à fase 08.

## 3. Próxima validação

A CI deve confirmar:
- módulo encontrado pelo import `setup_core.identity_mutation`;
- 14 testes das primitivas;
- compilação e suíte completa Python 3.12/3.14.

**Estado:** causa da falha identificada como omissão de caminho na árvore Git; restauração do módulo preparada; CI de confirmação pendente; nenhuma operação no host executada.

---

**Fim do registro 064.**

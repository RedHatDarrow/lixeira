# Registro de andamento 022 — CI aprovado do diagnóstico da fase 05

**Data:** 21/12/2026  
**Branch:** `main`  
**Commit validado:** `c365c219ef479dbc4922f9cce2ac242e0918b6ba`  
**Workflow run:** `50921551198`  
**Job:** `python-tests` — `157191271723`  
**Resultado:** success

O workflow validou `bash -n NEXT.sh`, compileall de `setup/src`, `setup/tests` e `setup/tools`, e a suíte completa com **134 testes, OK**. O coletor diagnóstico 008 e seus testes passaram.

Esta é evidência de CI no GitHub Actions; não equivale à validação do host. O diagnóstico em CachyOS ainda está pendente porque o relatório 005 registrou 128 testes com código de saída 1 e falha em `--status`/`--dry-run`, sem causa detalhada.

Após pull da `main`, executar `bash NEXT.sh` como usuário normal. O novo coletor preserva apenas nomes estáticos de testes, classes de exceção e códigos de causa allowlisted; mensagens e tracebacks brutos são descartados. Não executar `--install` ou `--rollback` para corrigir as falhas. A fase 07 continua bloqueada até revisar o relatório 006.

---

**Fim do registro 022.**

# Registro de andamento 026 — correção de escapes no diagnóstico do journal

**Data:** 21/12/2026  
**Branch:** `main`  
**Commit-base:** `a4144d1ec536bf52ca68849a905e1fd18e667004`  
**Estado da CI:** pendente neste commit

## Correção

Na revisão estática do commit de diagnóstico 025, foi identificado que algumas strings Python haviam recebido duas barras invertidas antes de `n`/`r`. Isso faria o coletor comparar os caracteres literais `\\n`/ `\\r` em vez de reconhecer as quebras de linha do journal legado e também tornaria as fixtures de teste diferentes de um manifesto linha-a-linha real.

Foram corrigidos os escapes no reconhecedor do cabeçalho `FORMAT=2` e nas fixtures dos testes. A lógica de leitura permanece limitada e somente leitura; não houve acesso nem alteração do journal do host nesta correção.

## Validação prevista

O GitHub Actions deverá confirmar `bash -n NEXT.sh`, compilação Python e suíte completa. A execução no host só deve ser repetida após CI PASS, para que o campo `root_journal_format` reflita a classificação estrutural correta.

A fase 05 continua bloqueada e o journal permanece intocado. A fase 07 permanece bloqueada. A SPEC não foi alterada.

---

**Fim do registro 026.**

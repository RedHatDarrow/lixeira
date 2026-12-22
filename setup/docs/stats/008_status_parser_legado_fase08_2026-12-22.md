# Status 008 — Fase 08: normalização do marcador OK no status legado

**Data:** 22/12/2026  
**Branch:** `main`  
**Base:** `276fe9af121663f3ff1b785e7b22494419f63f35`  
**CI da ferramenta de manutenção:** workflow #98 (`51165813202`), 329 testes PASS em Python 3.12 e 329 em Python 3.14.  
**CI da remoção do NEXT anterior:** workflow #99 (`51166036882`), ambos os jobs PASS.

## Achado

O componente `08_app_policy.py` usa `OK` para drop-ins íntegros no caminho `_legacy_status()`. O coletor 010 contava apenas `EXACT`, `AUSENTE` e `ALTERADO`. Assim, o status legado poderia retornar sucesso e o dry-run ser um no-op exato, mas o relatório seria classificado como `UNCLASSIFIED`/FAIL.

## Correção

O parser do coletor 010 agora normaliza o marcador allowlisted `OK` para a contagem `EXACT`. Foram preservadas a allowlist e a regra de não registrar caminhos, conteúdo ou mensagens arbitrárias. Um teste dedicado valida duas linhas `OK`, uma `AUSENTE` e um valor privado descartado.

Nenhum código de produção da fase 08, catálogo, manifesto, journal ou host foi alterado. A mudança é exclusivamente diagnóstica e precisa passar pela CI antes do handoff.

## Estado operacional

A ferramenta pontual de correção do modo do diretório está preparada em `tools/maintenance/001_reparar_modo_diretorio_fase08.py`, com quatro testes. A CI #98 passou com 329 testes em cada versão. O entrypoint herdado da coleta anterior foi removido em commit separado; CI #99 passou nos dois jobs. `NEXT.sh` está ausente neste estado preparatório.

Próximo passo: aprovar a CI da normalização `OK`, então criar um commit final com `NEXT.sh` para executar a correção condicional do modo e o coletor 010. A execução não inclui install/rollback, systemd, Polkit, sudo, chown ou alteração recursiva.

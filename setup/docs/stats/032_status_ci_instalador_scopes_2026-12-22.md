# 032 — CI aprovada do instalador controlado dos scopes

**Data:** 22/12/2026 (America/Sao_Paulo).  
**Código validado:** 76e40134dd0aa086311fc3559892ef582bdb3145.  
**Workflow:** [Validate setup project — execução #139](https://github.com/RedHatDarrow/lixeira/actions/runs/51232385850).

## Resultado da CI

Os dois jobs concluíram com sucesso:

| Ambiente | Suíte completa | Compileall | Bash / entrypoint |
|---|---:|---|---|
| Python 3.12 | 402 testes — PASS | PASS | PASS |
| Python 3.14 | 402 testes — PASS | PASS | PASS |

Os logs confirmam Ran 402 tests em cada versão. A validação de sintaxe do NEXT.sh (quando presente), do stub Bash da fase 07 e a compilação de setup/src, setup/tests e setup/tools também passaram.

## Endurecimento do gate de instalação

A revisão final acrescentou uma consulta read-only systemctl --user --no-pager show-environment. Seu resultado é reduzido a PASS/FAIL; o conteúdo do ambiente nunca é gravado. O gate agora exige:
- usuário normal e terminal interativo;
- XDG_RUNTIME_DIR real, privado e pertencente ao usuário;
- conexão funcional com o user manager;
- catálogo com 11 aplicações, cinco regras scope, 13 drop-ins desejados e nenhuma pendência prioritária;
- journal identity-v3 COMMITTED;
- sync --status e sync --dry-run PASS;
- plano exato CREATE=4, KEEP=9, UPDATE=1, REMOVE=0;
- snapshot inalterado.

Somente com todos esses requisitos o coletor 015 chamará uma vez sync --install. Depois verificará status, journal, 13 drop-ins EXACT e snapshot. Não chama rollback, recovery ou migração.

## Estado do host e próximo handoff

Nenhuma instalação foi executada no host nesta etapa. Não houve daemon-reload nem alteração dos drop-ins. O NEXT.sh continua ausente.

O próximo commit será o último antes da intervenção: adicionará somente o NEXT.sh executável, apontando para tools/info/015_instalar_catalogo_scopes.py. O usuário deverá executá-lo como usuário normal, em terminal interativo, sem sudo. O relatório sanitizado previsto é setup/log/info/019_fase09_instalacao_catalogo_scopes_<timestamp>.txt.

A instalação executará a transação identity-v3 da fase 08 e solicitará systemctl --user daemon-reload. Unidades já carregadas podem precisar que os aplicativos sejam reiniciados para que novas instâncias recebam a política; um PASS posterior não significa migração retroativa dos processos ativos. KIO continua não identificado, e Ghostty/Firefox não recebem regras novas.

**Estado:** CI #139 aprovada; coletor validado; handoff de instalação ainda não publicado; host inalterado.

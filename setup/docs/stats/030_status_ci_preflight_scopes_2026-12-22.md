# 030 — CI aprovada do preflight read-only de scopes

**Data:** 22/12/2026 (America/Sao_Paulo).  
**Código validado:** `636198c311e3b12a73ff2cca0ced27e7d85fc9e1`.  
**Workflow:** [Validate setup project — execução #132](https://github.com/RedHatDarrow/lixeira/actions/runs/51224769195).

## Resultado da CI

<badge color="success">CI aprovada</badge>

Os dois jobs concluíram com sucesso:

| Ambiente | Suíte completa | Compileall | Bash / entrypoint |
|---|---:|---|---|
| Python 3.12 | 391 testes — PASS | PASS | PASS |
| Python 3.14 | 391 testes — PASS | PASS | PASS |

Os logs confirmam `Ran 391 tests` e `OK` em ambas as versões. Também passaram compilação de todos os fontes Python, sintaxe Bash e validação do entrypoint.

## Plano que será conferido no host

- Quatro novos drop-ins de scope: CREATE.
- Nove drop-ins atualmente gerenciados: KEEP.
- Manifesto identity-v3: UPDATE.
- Nenhuma remoção: REMOVE=0.

A contagem de 13 em `build_desired()` refere-se somente a arquivos de drop-in; o manifesto é uma operação distinta do transactor.

## Próximo handoff

O próximo commit será exclusivamente o entrypoint raiz `NEXT.sh`, como último commit antes da execução. Ele chamará apenas `tools/info/014_preflight_catalogo_scopes_readonly.py`, que executa somente `sync --status`, `sync --dry-run` e a verificação de snapshot. Não instala, reverte, recupera, recarrega systemd ou controla unidades.

O relatório esperado é `setup/log/info/018_fase09_preflight_catalogo_scopes_<timestamp>.txt`. Depois de publicado o `NEXT.sh`, não haverá novos commits até o usuário executar o script e enviar o relatório.

**Estado:** CI aprovada; handoff final pronto para publicação. Nenhum comando host foi executado e nenhum drop-in/runtime foi alterado.

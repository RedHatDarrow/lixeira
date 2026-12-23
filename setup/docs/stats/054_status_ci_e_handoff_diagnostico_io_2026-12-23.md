# 054 — CI e handoff do diagnóstico read-only do controlador IO

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit de implementação corrigida:** `1d6cad9c16ff2ccd6add0a93fb2479b0aa36a08f`.  
**Workflow:** [#51355310052](https://github.com/RedHatDarrow/lixeira/actions/runs/51355310052).  
**Etapa:** aprovação da CI e publicação do último handoff antes da coleta host.

## CI aprovada

- Python 3.12: 439 testes, OK.
- Python 3.14: 439 testes, OK.
- `compileall`: PASS.
- Sintaxe dos scripts Bash e do NEXT entrypoint (quando presente): PASS.
- A falha da CI anterior #51354583408 foi corrigida no status 053: o teste localiza o coletor relativo à raiz `setup/`.

## Handoff publicado

O `NEXT.sh` na raiz:
- recusa execução como root;
- valida o symlink `PROJETO` para a pasta canônica `setup/`;
- valida que o coletor existe como arquivo regular e não é symlink;
- valida `python3`;
- executa exclusivamente `python3 setup/tools/info/017_diagnosticar_io_controller_readonly.py`.

O relatório esperado é `setup/log/info/021_diagnosticar_io_controller_<timestamp>.txt`. A coleta lê somente `cgroup.controllers` e `cgroup.subtree_control` nos destinos fixos, e consulta unidades catalogadas pelo user manager para agregar a categoria do pai imediato. Não usa sudo, não inicia aplicações nem carga artificial, não escreve em cgroups, não habilita controladores, não muda IOWeight e não altera unidades, catálogo, drop-ins ou políticas.

## Instrução de execução e sincronização

Atualizar a branch `main` local e executar `./NEXT.sh` na raiz do repositório como usuário normal, sem sudo. Após a execução, sincronizar o novo relatório para `setup/log/info/`.

Este é o último commit antes da ação host. Não publicar novos commits nem alterar o handoff até que o relatório seja recebido e revisado. Se a coleta retornar `REVIEW_REQUIRED` ou erro, preservar o relatório/terminal e não tentar habilitar o controlador nem mudar política.

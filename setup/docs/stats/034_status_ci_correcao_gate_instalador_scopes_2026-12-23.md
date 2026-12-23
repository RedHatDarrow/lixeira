# 034 — CI aprovada da correção do gate do instalador de scopes

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Correção validada:** a5470b694959b9c3f5c73e781754f011d8e71d0e.  
**Workflow:** [Validate setup project — execução #142](https://github.com/RedHatDarrow/lixeira/actions/runs/51237212095).

## Resultado da CI

Os dois jobs concluíram com sucesso:

| Ambiente | Suíte completa | Compileall | Bash / entrypoint |
|---|---:|---|---|
| Python 3.12 | 403 testes — PASS | PASS | PASS |
| Python 3.14 | 403 testes — PASS | PASS | PASS |

Os logs confirmam Ran 403 tests em ambas as versões. Também passaram a compilação de setup/src, setup/tests e setup/tools, sintaxe do stub Bash e validação do NEXT.sh quando presente.

## Regressão do TypeError

A correção encaminha manager_connection_state à chamada de install_gate_state() em collect(). O novo teste executa o coletor com catálogo/plano/snapshot simulados e a consulta do user manager em FAIL. O resultado precisa ser BLOCKED, install_attempted NO e somente duas chamadas de consulta (--status e --dry-run). Nenhuma chamada --install pode ocorrer.

## Estado do host e próximo passo

A execução anterior terminou antes do bloco de instalação, por isso não chamou sync --install nem daemon-reload. O NEXT.sh antigo foi removido no commit da correção. Nenhum novo comando de host está publicado neste commit.

A correção está aprovada. O handoff seguinte será um novo NEXT.sh como único arquivo do último commit, apontando para o coletor 015 corrigido. Ele exigirá usuário normal e terminal interativo, sem sudo, e repetirá o preflight imediatamente antes da instalação.

**Estado:** CI #142 PASS; correção validada; aguardando publicação do novo handoff.

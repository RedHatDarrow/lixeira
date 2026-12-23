# 049 — CI do registro da coleta runtime

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Commit validado:** `1c95ab25463320d3705ac9883eb926c922c9e54e`.  
**GitHub Actions:** [run #51350404557](https://github.com/RedHatDarrow/lixeira/actions/runs/51350404557).

## Resultado

- Python 3.12: PASS — 427 testes.
- Python 3.14: PASS — 427 testes.
- `compileall`: PASS.
- Sintaxe Bash das ferramentas mantidas: PASS.
- `NEXT.sh` foi removido do repositório; a árvore validada não contém o entrypoint.

## Estado

A SPEC 2.04, o status 048 e os guias passaram pela CI. O relatório host usado no
registro é sanitizado e não contém nomes/IDs dinâmicos, PIDs, caminhos cgroup
ou conteúdo bruto. Nenhum comando host foi executado pela CI.

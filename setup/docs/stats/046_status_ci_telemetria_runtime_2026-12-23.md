# 046 — CI da melhoria da telemetria runtime

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit validado:** `e67eb838e1b06bb635ac3854ff87bc8795f409c5`.  
**GitHub Actions:** [run #51340542179](https://github.com/RedHatDarrow/lixeira/actions/runs/51340542179).

## Resultado

- `python-tests (Python 3.12)`: PASS — 427 testes.
- `python-tests (Python 3.14)`: PASS — 427 testes.
- Compilação de `setup/src`, `setup/tests` e `setup/tools`: PASS.
- Sintaxe Bash das ferramentas e stubs retidos: PASS.
- Verificação de `NEXT.sh`: PASS; o entrypoint estava ausente durante a validação do commit de implementação.

## Escopo preservado

- Nenhuma execução no computador/host foi feita.
- Nenhum comando systemd, instalação, reload, rollback ou mudança de cgroup foi executado.
- `setup/data/app-policy.toml`, drop-ins e políticas instaladas permanecem inalterados.
- O coletor 016 e os novos testes passaram em ambas as versões Python.
- O handoff de coleta real, se necessário, deve ser publicado em um commit separado com `NEXT.sh` como último commit antes da execução no host.

## Próximo passo

Preparar um handoff único e somente leitura para executar o coletor 016 atualizado no computador; após a publicação desse handoff, não fazer outros commits até a revisão do relatório gerado.

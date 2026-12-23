# 053 — Correção do caminho de importação do coletor IO

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit analisado:** `6b8246ad6263529d780ff0813f91ac2343f01726`.  
**Workflow:** [#51354583408](https://github.com/RedHatDarrow/lixeira/actions/runs/51354583408).  
**Etapa:** correção de fixture identificada pela primeira CI do coletor 017.

## Falha observada

Os dois jobs (Python 3.12 e 3.14) passaram por sintaxe Bash e compileall, mas falharam ao importar `test_info_collector_017`. A fixture usava `Path(__file__).with_name(...)`, procurando o código em `setup/tests/017_diagnosticar_io_controller_readonly.py`, enquanto o coletor corretamente reside em `setup/tools/info/`.

A execução completa reportou 428 testes, com um erro de importação. Os 12 casos do novo módulo não chegaram a executar.

## Correção

O teste agora deriva a raiz do projeto pelo diretório pai de `tests/` e monta o caminho do coletor como `setup/tools/info/017_diagnosticar_io_controller_readonly.py`. O código de produção e o escopo do coletor não foram alterados.

## Integridade

Nenhuma coleta host foi executada. Nenhum comando systemd ou arquivo cgroup foi consultado. Não houve alteração de catálogo, política, unidade, drop-in, slice ou cgroup. `NEXT.sh` permanece ausente enquanto a CI é repetida.

## Próxima etapa

Executar a CI completa nas versões suportadas. Só após ambos os jobs passarem, publicar o status de handoff e `NEXT.sh` num commit final separado.

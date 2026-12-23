# 041 — Correção da fixture de consulta do system manager

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Base:** `4a8106dac9098b18f19cc735a2d9e7f6af908572`.  
**CI anterior:** [workflow #51258681603](https://github.com/RedHatDarrow/lixeira/actions/runs/51258681603).

## Diagnóstico

A CI anterior passou pela compilação, mas a regressão nova de
`query_system_ancestors()` falhou porque a resposta simulada concatenava as
três propriedades em uma única linha. O parser real espera o formato de
`systemctl show`: uma propriedade por linha.

## Correção

A fixture agora gera `Id`, `ControlGroup` e `MemoryLow` em linhas
separadas, preservando o caminho e o valor apenas no objeto de teste. O teste
continua exigindo `systemctl --no-pager show` sem `--user` e verifica que
os três ancestrais são classificados como ALIGNED quando propriedades e
MemoryLow de 4 GiB correspondem ao contrato.

## Estado

Nenhuma coleta foi executada no host. Nenhum catálogo, drop-in, cgroup ou
unidade foi alterado. A CI corrigida e o handoff host permanecem pendentes;
`NEXT.sh` continua ausente.

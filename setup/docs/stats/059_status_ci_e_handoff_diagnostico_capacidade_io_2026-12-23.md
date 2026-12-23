# 059 — CI e handoff do diagnóstico de capacidade de I/O

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit de implementação corrigida:** `d48c2107556c28079f1a2befabbe37200f6917c9`.  
**CI:** [#51372319615](https://github.com/RedHatDarrow/lixeira/actions/runs/51372319615).  
**Coletor:** `tools/info/018_diagnosticar_capacidade_io_readonly.py`.  
**Relatório esperado:** `log/info/022_capacidade_controle_io_<timestamp>.txt`.

## CI aprovada

A primeira execução #51371270642 compilou os fontes, mas revelou dois
fixtures sysfs incompletos: faltavam links `/sys/dev/block` para os
dispositivos finais após resolver partições e slaves. O commit de correção
d48c210 adicionou esses links, passou a usar a lista de membros do Btrfs
quando mountinfo apresenta um major/minor sintético e acrescentou um teste
da renderização efetiva e sanitizada do relatório.

A CI #51372319615 terminou com sucesso:
- Python 3.12: 456 testes aprovados.
- Python 3.14: 456 testes aprovados.
- `compileall`: PASS.
- Sintaxe de todos os scripts Bash e do NEXT.sh: PASS.

## Handoff

O NEXT.sh da raiz valida que `PROJETO` é um symlink para `setup/` e
executa somente o coletor 018 com Python 3. Requer usuário normal; não
usar sudo. O coletor faz leitura de mountinfo, sysfs, configuração
allowlisted do kernel, scheduler ativo, IOCost e enumeração Btrfs
somente quando aplicável. O comando Btrfs usado é exclusivamente
`filesystem show --raw --mounted`.

O relatório esperado contém somente estados e contagens; não registra
nomes/IDs de dispositivos, major/minor, paths, UUIDs, labels, conteúdo
bruto ou ambiente. A coleta também não altera scheduler, IOCost,
IOAccounting, cgroups, unidades, IOWeight, catálogo ou política.

## Estado e próximo passo

O NEXT.sh deste commit é o último commit antes da ação host, conforme o
protocolo. A coleta ainda não foi executada e não há resultado de runtime
a interpretar. Atualize a branch `main`, execute `./NEXT.sh` na raiz
como usuário normal e sincronize o relatório 022. Não serão publicados
outros commits até a revisão dessa coleta.

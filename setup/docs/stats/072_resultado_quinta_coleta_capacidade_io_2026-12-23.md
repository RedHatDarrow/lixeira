# 072 — Resultado da quinta coleta de capacidade de controle de I/O

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Handoff:** `f32d6c73d1617eca7bcf78d92a4a5e63fbe5d817`.  
**Commit do relatório:** `7dc0d07a5e4520ff88f52bc45fbc153bdeb08b5a`.  
**Relatório:** `log/info/022_capacidade_controle_io_20261223T195905_484795Z.txt`.  
**CI do relatório:** #197 (`51425183425`), aprovada.

## Resultado estrutural

- `/proc/filesystems`: leitura PASS, 26 entradas válidas.
- Montagens: 39 entradas totais; 22 pseudo/remotas, oito lógicas, sete Btrfs sintéticas, uma montagem `nodev` e uma entrada de bloco.
- A única montagem local anteriormente não resolvida foi classificada como `nodev`: `mountinfo_nodev_skipped_total=1`; `mountinfo_unresolved_local_total=0`.
- Todos os contadores de falhas de resolução mountinfo ficaram em zero.
- Inventário Btrfs: um filesystem e um dispositivo declarado; o caminho userspace permaneceu ausente, mas um link sysfs e um registro devinfo coerentes recuperaram o dispositivo. `missing=0`; recuperação=1; inventário completo.
- Mapeamento: um dispositivo de backing; todos os contadores de falha de mapeamento em zero.
- `backing_topology: COMPLETE`; `RESULTADO_GLOBAL: PASS`.

## Capacidade e interpretação

O agregado foi `AVAILABLE_INACTIVE`, não `SUPPORTED`:
- BFQ: zero ativos; um disponível/inativo.
- IOCost: zero habilitados; um disponível/inativo.
- Controlador `io` disponível na raiz; leitura de `io.cost.qos` PASS.

O estado significa que o coletor reconheceu os mecanismos no kernel, mas nenhum estava ativo para o dispositivo. O PASS atesta a completude estrutural da coleta, não enforcement nem eficácia de `IOWeight`.

A auditoria 021 permanece um bloqueio independente da topologia do dispositivo: `io` não estava habilitado para os filhos de `session.slice`, `app-graphical.slice` e `app-interactive.slice`. Essas slices continham 13 unidades ativas catalogadas. Portanto, a disponibilidade do controlador na raiz não significa que as unidades filhas recebam interfaces IO próprias.

## Decisão

Mantida a conclusão do status 056: o caminho de armazenamento do equipamento de referência não tem controle efetivo de carga de I/O em uso. Não ativar BFQ, IOCost, `io.cost.qos`, `IOAccounting` ou controladores; não alterar cgroups, slices, unidades, `IOWeight`, catálogo ou políticas. `IOWeight=300` permanece como intenção portátil para outros equipamentos compatíveis.

A coleta não alterou configuração host. O handoff foi consumido; sem nova ação host necessária, `NEXT.sh` foi removido. Uma futura máquina ou outro caminho de armazenamento exige nova coleta read-only antes de qualquer conclusão específica.

## Validação

CI #197: 470 testes aprovados em Python 3.12 e 470 em Python 3.14; `compileall`, sintaxe de `NEXT.sh` e sintaxe Bash mantida: PASS. A CI do commit documental deste status ainda será executada.

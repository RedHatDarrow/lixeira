# 068 — Classificação allowlist de mountinfo após a terceira coleta 022

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit-base da análise:** `937fb063cee334ca39ca1c7785724a83f05a691c`.  
**Relatório:** `022_capacidade_controle_io_20261223T190623_034756Z.txt`.  
**Etapa:** ajuste diagnóstico implementado; CI e novo handoff pendentes.

## Resultado da terceira coleta

A leitura de mountinfo, configuração do kernel, controlador IO e
`io.cost.qos` passou. Foram observadas 38 entradas de mountinfo, sete
montagens lógicas, 22 pseudo/remotas e sete entradas Btrfs sintéticas.

O inventário Btrfs declarou um filesystem e um dispositivo. O caminho
userspace reportado não passou em `stat()` (`PATH_MISSING`), mas a
interface sysfs do kernel forneceu um link de dispositivo válido e um
registro `devinfo` coerente. A recuperação foi concluída:
`btrfs_inventory_complete: YES`,
`btrfs_sysfs_recovered_filesystems_total: 1`,
`btrfs_sysfs_device_missing_total: 0`. O contador de erro do inventário
continua em um porque preserva a falha original do caminho userspace; isso
não invalida a recuperação sysfs, cujos gates passaram.

Uma montagem local fora do inventário Btrfs permaneceu não resolvida:
`DEVICE_ENTRY_MISSING=1` e
`mountinfo_unresolved_fs_other_total=1`. Não houve falha de permissão,
metadado inválido/divergente ou mountinfo malformado. A coleta não preserva
o nome do filesystem, a origem ou o mountpoint; portanto, não permite
afirmar qual classe real foi agrupada em `other`. A topologia permaneceu
`INCOMPLETE`, a capacidade `UNKNOWN` e o resultado global
`REVIEW_REQUIRED`.

O dispositivo Btrfs mapeado foi classificado com BFQ/IOCost disponíveis,
porém inativos. Esse estado individual não permite concluir a capacidade
global enquanto a outra montagem local não puder ser mapeada.

## Ajuste do coletor

A allowlist fixa de classes de filesystem de mountinfo agora distingue
`fuseblk` de `other`. `fuseblk` não é classificado como montagem lógica
`fuse`/`fuse.*`, nem ignorado: permanece sujeito à mesma validação da
identidade de bloco em `/sys/dev/block`. Se a resolução falhar, a coleta
continua incompleta e a capacidade continua `UNKNOWN`.

A alteração não afirma que o filesystem não identificado desta coleta seja
`fuseblk`; ela apenas permite distinguir essa classe em uma nova execução.
Valores arbitrários continuam no bucket `other`, sem ecoar dados brutos.
O teste cobre a classificação, o bloqueio da topologia e a ausência de
vazamento de origem/mountpoint/dispositivo; o teste existente continua
cobrindo classes desconhecidas.

## Salvaguardas e validação

Nenhum scheduler, IOCost, IOAccounting, controlador cgroup, unidade, slice,
IOWeight, catálogo ou política foi alterado. Nenhum comando de instalação,
recovery, rollback ou workload foi executado.

A CI desta alteração está pendente. O `NEXT.sh` consumido no handoff
anterior será removido antes do commit de código/documentação. Após CI
aprovada, a próxima coleta será publicada em um novo handoff isolado,
com `NEXT.sh` como último commit.

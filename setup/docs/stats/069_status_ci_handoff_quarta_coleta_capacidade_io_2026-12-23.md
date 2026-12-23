# 069 — CI aprovada e preparação do quarto handoff de capacidade de I/O

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit de implementação:** `972fbc605acb1049bacfaa12f1ec2f962646be84`.  
**Workflow:** CI #189 (`51416919723`).  
**Coletor:** `tools/info/018_diagnosticar_capacidade_io_readonly.py`.

## Validação

A CI #189 terminou com sucesso:
- Python 3.12: 467 testes aprovados;
- Python 3.14: 467 testes aprovados;
- `compileall`: PASS;
- sintaxe dos scripts Bash mantidos: PASS.

A revisão adicionou `fuseblk` ao conjunto allowlisted de classes de
filesystem em mountinfo, com teste que verifica sua classificação em
contador fixo, a preservação do bloqueio da topologia diante de
`DEVICE_ENTRY_MISSING` e a ausência de vazamento da origem, mountpoint
ou dispositivo no relatório. O teste anterior continua garantindo que
classes desconhecidas sejam agrupadas em `other`.

O `NEXT.sh` do handoff anterior foi removido no commit de implementação.
Ele permaneceu ausente durante esta CI.

## Próximo handoff

Após este registro documental e sua CI, será publicado um novo
`NEXT.sh` em commit isolado. Ele validará `PROJETO -> setup/` e executará
somente o coletor 018 como usuário normal, sem sudo. A saída esperada é um
novo relatório sanitizado
`022_capacidade_controle_io_<timestamp>.txt`.

O objetivo da nova coleta é descobrir se a montagem local antes agrupada
em `other` corresponde a uma classe allowlisted como `fuseblk`, sem
presumir isso antes de obter evidência. Mesmo com uma classe reconhecida,
a capacidade continuará UNKNOWN enquanto o dispositivo não puder ser
resolvido e validado por sysfs.

## Limites

Não habilitar BFQ/IOCost ou IOAccounting, não alterar scheduler,
controladores, cgroups, unidades, slices, IOWeight, catálogo ou política.
O `NEXT.sh` será o último commit antes da execução host; nenhum commit
adicional será publicado até que o relatório seja sincronizado e revisado.

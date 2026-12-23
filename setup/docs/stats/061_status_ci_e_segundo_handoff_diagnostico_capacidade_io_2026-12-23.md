# 061 — CI e segundo handoff do diagnóstico de capacidade de I/O

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit da correção:** `17bbe273702ad2f9497dddc94c00618146f73cb2`.  
**CI:** [#51378464753](https://github.com/RedHatDarrow/lixeira/actions/runs/51378464753).  
**Coletor:** `tools/info/018_diagnosticar_capacidade_io_readonly.py`.  
**Relatório esperado:** `log/info/022_capacidade_controle_io_<timestamp>.txt`.

## Correção aprovada

A primeira coleta 022 ficou em UNKNOWN por topologia INCOMPLETE. A
revisão do coletor identificou a classificação de overlay/FUSE lógico
como mount local sem dispositivo de bloco e corrigiu essa separação.
Mounts locais não reconhecidos continuam bloqueando uma conclusão
positiva. O coletor agora registra contagens sanitizadas de:
- entradas mountinfo de bloco, pseudo/remote, lógicas, Btrfs sintéticas,
  locais não resolvidas e malformadas;
- filesystems e dispositivos Btrfs declarados/reportados/validados;
- falhas de mapeamento sysfs, slaves, partições e backing loop;
- dispositivos com scheduler desconhecido.

O relatório agora usa linhas reais, não separadores literais `\\n`.
IOCost só é considerado disponível quando a configuração do kernel
está explicitamente `y` ou `m`; caso contrário, UNKNOWN.

## CI

A CI #51378464753 terminou com sucesso:
- Python 3.12: 456 testes aprovados;
- Python 3.14: 456 testes aprovados;
- `compileall`: PASS;
- sintaxe Bash: PASS.

## Segundo handoff

O NEXT.sh deste commit é o último commit antes da coleta host. Ele
valida `PROJETO -> setup/` e executa somente o coletor 018 com Python 3,
como usuário normal e sem sudo. O relatório é criado em
`setup/log/info/022_capacidade_controle_io_<timestamp>.txt`.

O coletor continua estritamente read-only. Não troca scheduler, não
habilita/configura IOCost, não habilita IOAccounting, não escreve
controladores/cgroups e não altera unidades, IOWeight, catálogo ou
política. Os contadores novos não revelam nomes de filesystem,
dispositivos, major/minor, paths, mountpoints, UUIDs, labels ou conteúdo
bruto.

Após atualizar a branch `main`, execute `./NEXT.sh` na raiz como
usuário normal e sincronize o relatório novo. Não publique commits
adicionais até a revisão da segunda coleta.

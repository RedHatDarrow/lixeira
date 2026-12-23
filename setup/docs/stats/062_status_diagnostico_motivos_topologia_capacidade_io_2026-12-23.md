# 062 — Diagnóstico por causa para topologia de capacidade de I/O

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** \`main\`.  
**Commit-base:** \`d0ff655b8f23774bad3c2e7406f8224b005e0a09\`.  
**Coletor:** \`tools/info/018_diagnosticar_capacidade_io_readonly.py\`.  
**Testes:** \`tests/test_info_collector_018.py\`.

## Evidência que motivou a etapa

A segunda coleta \`022_capacidade_controle_io_20261223T162015_835497Z.txt\`
removeu os falsos bloqueios de overlay/FUSE e as falhas de mapeamento sysfs,
mas ainda registrou uma montagem local não resolvida e um caminho Btrfs
reportado sem validação. Como o coletor anterior reduzia essas causas a
contadores agregados, não era possível distinguir ausência de entrada sysfs,
falha de permissão, divergência do atributo \`dev\` ou falha de \`stat()\`.

## Implementação

- A resolução de \`/sys/dev/block\` agora retorna estado detalhado e exige que
  o atributo \`dev\` do nó resolvido corresponda ao major/minor solicitado.
- O relatório possui buckets estáticos para entrada sysfs ausente/inacessível,
  caminho inseguro, metadado ausente/inválido/inacessível e identidade divergente.
- O inventário Btrfs diferencia quantidade declarada divergente, caminho
  inválido/ausente, permissão negada, componente que não é diretório, erro
  genérico de \`stat()\`, destino que não é dispositivo de bloco e identidade
  inválida.
- Caminhos Btrfs reportados continuam sendo validados individualmente mesmo
  quando a quantidade declarada diverge; os dispositivos só são aceitos para
  mapeamento quando o inventário inteiro está completo.
- Todos os motivos são chaves fixas e contagens. Nenhum caminho, nome de
  filesystem, nome de dispositivo, major/minor, UUID, label ou saída bruta é
  incluído no relatório.
- Qualquer falha de topologia continua bloqueando uma conclusão positiva:
  \`proportional_io_capacity\` permanece \`UNKNOWN\` em inventário incompleto.

## Testes adicionados

Cobrem estado de permissão negada, identidade divergente e confinamento sysfs,
motivos distintos para mountinfo, falhas específicas de validação Btrfs e
ausência de vazamento dos caminhos nas linhas do relatório.

## Estado

A alteração é somente diagnóstica/read-only. Não modifica scheduler, IOCost,
IOAccounting, controladores cgroup, unidades, IOWeight, catálogo ou política.
A CI desta revisão ainda precisa ser executada. Depois da aprovação, o próximo
handoff deverá adicionar um novo \`NEXT.sh\` como último commit para repetir
somente a coleta read-only no host de referência.

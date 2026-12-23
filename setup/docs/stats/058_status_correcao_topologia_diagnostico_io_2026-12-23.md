# 058 — Correção da topologia e dos testes do diagnóstico de I/O

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit-base:** `e5ef13f33ed2e2b28912e0b44dfbce8d93360d23`.  
**CI inicial:** [#51371270642](https://github.com/RedHatDarrow/lixeira/actions/runs/51371270642).  
**Etapa:** correção após a primeira validação automatizada.

## Falha inicial

A CI #51371270642 compilou o coletor e os testes nos dois Pythons, mas
falhou em dois fixtures de topologia. Os fixtures criavam o link sysfs
da partição ou do device-mapper, mas não criavam os links
`/sys/dev/block` correspondentes aos dispositivos físicos finais.
A função percorreu as relações da partição e dos slaves, mas os
dispositivos terminais não podiam ser resolvidos sem esses links. Não
houve falha em testes da política existente.

## Correções

- Acrescentados os links `/sys/dev/block` para os discos pais e cada
  slave nos fixtures.
- Mountinfo Btrfs agora delega a identificação dos membros à lista
  obtida por `btrfs filesystem show --raw --mounted`, em vez de marcar
  incompleto quando o major/minor do filesystem não resolve diretamente
  em sysfs.
- A contagem declarada de dispositivos Btrfs continua sendo comparada
  com todas as entradas válidas; divergência mantém UNKNOWN.
- Extraída a função `render_report`; o teste verifica o relatório
  sanitizado realmente gerado, inclusive contagens, estado PARTIAL e
  ausência de paths/nome/major/minor.
- A validação geral exige leitura completa da configuração do kernel
  para marcar RESULTADO_GLOBAL PASS.

## Estado

O coletor continua read-only. Não troca scheduler, não habilita IOCost,
não altera cgroups, IOWeight, unidades, catálogo ou política. O NEXT.sh
continua ausente até que a CI aprovada permita publicar o handoff final.

A nova CI deste commit ainda está pendente. A coleta host não foi executada.

# 056 — Avaliação de accounting e capacidade de controle de I/O

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit-base:** `a16a453c15185cf0ce6c1af98e3e00c63f7d845a`.  
**Etapa:** revisão documental e decisão de arquitetura; sem execução host.

## Conclusão

A contabilidade de I/O e o controle proporcional de carga são recursos
diferentes. `IOAccounting=yes` liga o accounting de bloco no cgroup v2.
`IOWeight=300` expressa uma participação relativa entre unidades irmãs,
mas só tem enforcement onde um mecanismo compatível está ativo para o
dispositivo de backing.

O equipamento de referência não dispõe atualmente de controle efetivo de
carga de I/O no caminho de armazenamento utilizado. Essa limitação é
específica do equipamento/caminho, não do projeto. O valor
`IOWeight=300` permanece como intenção portátil para outros equipamentos
compatíveis e não deve ser removido nem descrito como efetivo neste host.

## Achados documentais

- O systemd documenta `IOAccounting=` desde a versão 230. A opção controla
  o controlador `io` na hierarquia unificada e ativa contabilidade de
  bloco.
- `IOAccounting=` tem propagação implícita: ligá-lo em uma unidade também
  ativa accounting para as unidades na mesma slice, nas slices ancestrais
  e nas unidades contidas nelas. Não é necessariamente restrito à unidade
  ou slice onde foi declarado.
- O systemd habilita os controladores necessários automaticamente para
  a hierarquia de unidades; não é necessário escrever diretamente em
  `cgroup.subtree_control`.
- `io.stat` contém contadores read-only por dispositivo. Sua ausência
  numa unidade não significa ausência de atividade; indica que a interface
  não está disponível naquele cgroup/estado.
- `io.weight` é um peso relativo entre cgroups irmãos. Sua presença ou
  a aceitação de `IOWeight=` não comprova que o dispositivo esteja
  aplicando esse peso.
- BFQ suporta cgroup v2 e compartilhamento proporcional, mas requer
  `CONFIG_BFQ_GROUP_IOSCHED` e precisa ser o scheduler ativo no
  dispositivo.
- IOCost depende de `CONFIG_BLK_CGROUP_IOCOST`; o controle proporcional
  é configurado por dispositivo em `io.cost.qos` e precisa estar
  habilitado (`enable=1`). O controlador começa desabilitado.
- A documentação BFQ registra overhead de processamento por requisição;
  o overhead do accounting e do caminho do equipamento de referência
  ainda não foi medido. Não presumir custo zero.

## Decisões

1. Preservar `IOWeight=300` na configuração portátil atual.
2. Não remover nem reinterpretar o recurso globalmente com base no
   hardware de referência.
3. Não trocar scheduler, ativar IOCost, habilitar `IOAccounting=` ou
   alterar cgroups/unidades nesta etapa.
4. A próxima implementação será um coletor read-only e sanitizado para
   detectar capacidade por dispositivo de backing. Ele deve distinguir
   suporte ativo, mecanismo disponível porém inativo, não suportado,
   desconhecido e resultado agregado parcial (`PARTIAL`).
5. A detecção deve contemplar dispositivos empilhados e filesystems
   multidispositivo. Se o mapeamento não for completo, reportar
   `UNKNOWN`; nunca inferir suporte total a partir de um único dispositivo.
6. A avaliação de `IOAccounting=` será separada, em teste controlado,
   pois seu alcance implícito pode abranger uma parte ampla da árvore
   do user manager. Medir propagação e overhead antes de qualquer proposta
   persistente/runtime.

## Integridade e segurança

Nenhum código funcional, catálogo, unidade, drop-in, política, scheduler,
parâmetro IOCost, controlador ou cgroup foi alterado. Nenhum comando foi
executado no host e não há handoff `NEXT.sh` pendente. O trabalho desta
etapa foi documental; testes de runtime e benchmark não foram realizados.

## Referências

- systemd resource control:
  https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html
- Linux cgroup v2:
  https://docs.kernel.org/admin-guide/cgroup-v2.html
- Linux BFQ:
  https://docs.kernel.org/block/bfq-iosched.html


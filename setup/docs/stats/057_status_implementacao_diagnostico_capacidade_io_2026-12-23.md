# 057 — Implementação do diagnóstico read-only de capacidade de I/O

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit-base:** `f5daf26e2335c21a6051a7e9cab135abe04a3c44`.  
**Etapa:** implementação do coletor 018; CI e coleta host pendentes.

## Implementação

Criado `tools/info/018_diagnosticar_capacidade_io_readonly.py` e
`tests/test_info_collector_018.py`.

O coletor:
- lê `/proc/self/mountinfo` para obter os dispositivos associados aos
  filesystems montados;
- usa `/sys/dev/block` e a árvore `/sys/devices` para mapear partições
  para seus discos pais e percorrer todos os slaves de dispositivos
  empilhados (por exemplo, device-mapper/RAID);
- quando Btrfs está montado, executa apenas
  `btrfs filesystem show --raw --mounted` e valida que todas as entradas
  de dispositivos correspondam à contagem anunciada;
- consulta, sem registrar conteúdo, as opções de kernel
  `CONFIG_IOSCHED_BFQ`, `CONFIG_BFQ_GROUP_IOSCHED` e
  `CONFIG_BLK_CGROUP_IOCOST`;
- verifica scheduler ativo por dispositivo, `io.cost.qos` na raiz cgroup
  e disponibilidade do controlador `io`;
- agrega estados sem nomes, caminhos, UUIDs, labels ou major/minor.

Estados: SUPPORTED, AVAILABLE_INACTIVE, UNSUPPORTED, UNKNOWN e PARTIAL.
Mapeamento incompleto, filesystem/loop de backing não resolvido ou
dispositivo desconhecido impede uma conclusão positiva e resulta em
UNKNOWN. PARTIAL só é usado quando os estados conhecidos dos dispositivos
mapeados divergem.

## Salvaguardas

A ferramenta é read-only. Não troca scheduler, não habilita/configura
IOCost, não escreve em `cgroup.subtree_control`, não altera
`IOWeight`, unidades, slices, cgroups, TOML ou políticas. O comando
Btrfs é exclusivamente de consulta. O relatório futuro usará
`022_capacidade_controle_io_<timestamp>.txt` e preservará somente estados
e contagens.

O resultado mede capacidade do backend, não confirma que o peso esteja
propagado até uma unidade específica. Essa segunda condição continua
coberta pela auditoria 017 da hierarquia cgroup.

## Validação e continuidade

- Testes novos adicionados para configuração de kernel, scheduler BFQ,
  IOCost, estados combinados, mountinfo, Btrfs, partições, dispositivos
  empilhados, loop devices e sanitização.
- CI ainda pendente para este commit.
- Coleta host ainda não executada; `NEXT.sh` permanece ausente neste
  commit, conforme protocolo.
- Próxima ação: aguardar CI aprovada, publicar handoff final isolado e
  executar o coletor como usuário normal. Não solicitar troca de scheduler
  nem ativação de IOCost.

## Referências

- Kernel BFQ: https://docs.kernel.org/block/bfq-iosched.html
- Kernel cgroup v2: https://docs.kernel.org/admin-guide/cgroup-v2.html
- Kernel sysfs: https://www.kernel.org/doc/html/latest/filesystems/sysfs.html
- Btrfs filesystem show: https://btrfs.readthedocs.io/en/stable/btrfs-filesystem.html

# 060 — Resultado da primeira coleta de capacidade de controle de I/O

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit-base:** `4636cc93f4d506c7b9f547e53930bc83eb0ca5aa`.  
**Relatório:** `setup/log/info/022_capacidade_controle_io_20261223T160442_332023Z.txt`.  
**Etapa:** análise e correção do diagnóstico; nova coleta pendente.

## Resultado observado

As leituras de mountinfo, inventário Btrfs, configuração do kernel,
controlador IO na raiz e `io.cost.qos` retornaram PASS. Um dispositivo
de backing foi mapeado. BFQ e IOCost apareceram como disponíveis/inativos
nesse dispositivo. Entretanto:
- `backing_topology: INCOMPLETE`;
- `proportional_io_capacity: UNKNOWN`;
- `RESULTADO_GLOBAL: REVIEW_REQUIRED`.

O estado global permanece indeterminado. Não é correto concluir
`SUPPORTED` nem `UNSUPPORTED` a partir desta fotografia.

## Causa provável e correção

A revisão do parser mostrou que montagens lógicas sem dispositivo de
bloco direto, em particular `overlay` e `fuse.*`, eram classificadas
como mount local não resolvido. Isso pode gerar falso UNKNOWN quando o
backing real já está representado por um filesystem local montado (por
exemplo, Btrfs). A correção conta overlay/FUSE lógicos separadamente,
preserva como incompletos os filesystems locais desconhecidos e mantém
pseudo/remote em bucket próprio. Não transforma qualquer filesystem
desconhecido em seguro.

O relatório anterior também foi gravado numa única linha: a função de
renderização usava o separador literal `\\n`. A versão corrigida usa
newline real e acrescenta somente contagens estáticas para:
- entradas mountinfo mapeadas, ignoradas por serem pseudo/remote ou
  lógicas e mounts locais não resolvidos/malformados;
- inventário Btrfs: filesystems, dispositivos declarados/reportados/
  validados e erros;
- falhas de mapeamento sysfs, slaves, partição e loop;
- dispositivos cujo estado do scheduler permanece desconhecido.

IOCost agora exige que `CONFIG_BLK_CGROUP_IOCOST` esteja explicitamente
como `y` ou `m`; ausência da configuração retorna UNKNOWN em vez de
inferir AVAILABLE_INACTIVE.

## Salvaguardas

O coletor segue read-only. Nenhum scheduler, IOCost, IOAccounting,
cgroup, unidade, IOWeight, catálogo ou política foi alterado. O relatório
e os contadores nunca registram nome/tipo arbitrário de filesystem,
device name, major/minor, path, source, mountpoint, UUID, label, conteúdo
bruto ou ambiente. O resultado deve permanecer UNKNOWN se ainda houver
qualquer parte local de backing sem resolução.

## Próximo passo

Após CI aprovada, publicar um novo NEXT.sh como último commit e repetir a
coleta 018. A nova coleta verificará se a correção remove o falso
incompleto e, se não, mostrará o bucket de causa sem revelar a identidade
do dispositivo ou da montagem.

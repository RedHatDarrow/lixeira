# 070 — Catálogo nodev do kernel para classificação de mountinfo

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit-base:** `37804140097bac0dcd8dddc9e33cd50c88bbdbac`.  
**Relatório:** `022_capacidade_controle_io_20261223T192646_320684Z.txt`.  
**CI da sincronização do relatório:** #192 (`51419171436`), 467 testes por versão Python.  
**Etapa:** implementação read-only concluída; CI e nova coleta pendentes.

## Resultado da quarta coleta

A coleta teve 39 entradas mountinfo, 22 pseudo/remotas, oito lógicas,
sete entradas Btrfs sintéticas, uma entrada de bloco mapeada e uma
montagem local não resolvida. O único motivo de resolução foi
`DEVICE_ENTRY_MISSING=1`; não houve falha de permissão, metadado
ausente/inválido/divergente, erro de leitura ou mountinfo malformado.

A classe `fuseblk` teve contador zero, enquanto
`mountinfo_unresolved_fs_other_total=1`. Portanto, a inclusão dessa
classe na allowlist não resolveu o caso. O nome do filesystem, origem e
mountpoint foram corretamente descartados; não há evidência suficiente
para nomear a montagem.

O inventário Btrfs foi recuperado por sysfs e permaneceu completo:
um filesystem, um dispositivo declarado, um link de dispositivo válido,
um registro devinfo, zero dispositivos marcados como missing e uma
recuperação. O contador de erro do inventário permanece um para registrar
o alias userspace ausente; a recuperação sysfs passou todos os gates.
O dispositivo Btrfs mapeado continuou com BFQ/IOCost disponíveis, porém
inativos. A topologia geral permanece INCOMPLETE, capacidade UNKNOWN e
resultado REVIEW_REQUIRED por causa da outra montagem local.

## Alteração 2.23

A allowlist estática não cobre todas as implementações de filesystem
presentes em diferentes kernels. A nova versão consulta
`/proc/filesystems` e interpreta a marca `nodev`, documentada em
`proc_filesystems(5)`, como indicação de que o filesystem não requer um
dispositivo de bloco para montagem.

A função de parser aceita somente linhas no formato do kernel, valida
nomes e rejeita duplicatas/linhas inválidas. Os nomes são mantidos em
memória e nunca registrados. O relatório adiciona:
- estado de leitura/validação do catálogo;
- quantidade de entradas nodev reconhecidas no catálogo;
- contagem de mounts que foram classificados como nodev.

Filesystems lógicos `overlay` e `fuse.*`, pseudo/remote já conhecidos
e Btrfs continuam com suas regras específicas. Filesystems locais como
`fuseblk` continuam precisando de identidade de bloco resolvida em sysfs.
A falha ou invalidade de `/proc/filesystems` força topologia incompleta e
UNKNOWN, mesmo quando os demais pré-requisitos passam.

## Salvaguardas

A alteração é somente leitura: não executa montagem, desmontagem,
modificação EFI, scheduler, IOCost, IOAccounting, alteração de
controladores/cgroups, unidades, slices, IOWeight, catálogo ou política.
Nenhum nome ou conteúdo de filesystem é gravado; o relatório permanece
agregado e sanitizado.

A CI e a quinta coleta host ainda estão pendentes. O `NEXT.sh`
consumido será removido no commit de implementação/documentação. Após
aprovação, um novo handoff isolado será publicado como último commit antes
da próxima coleta.

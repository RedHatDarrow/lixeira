# 065 — Correlação com sysfs Btrfs e classe de filesystem em mountinfo

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** \`main\`.  
**Coleta analisada:** \`022_capacidade_controle_io_20261223T182826_607291Z.txt\`.  
**Commit com a coleta:** \`ab8fd997f4ce2142dd219fa4e5deccb9ea7fb108\`.

## Resultado observado

A coleta mais recente manteve 38 entradas de mountinfo, 22 pseudo/remotas
ignoradas e 7 montagens lógicas ignoradas. Uma montagem local ficou sem
resolução por \`DEVICE_ENTRY_MISSING\`; não houve permissão negada, divergência
do atributo \`dev\` ou falha de leitura da raiz sysfs.

O inventário Btrfs declarou um filesystem e um dispositivo. O caminho
reportado falhou com \`PATH_MISSING\`; não houve permissão negada, erro de
\`stat()\` ou alvo que não fosse dispositivo de bloco. A topologia permaneceu
INCOMPLETE e a capacidade \`UNKNOWN\`. O relatório não informa se o alvo real
continua presente em sysfs; por isso não se deve concluir que o hardware
esteja ausente.

## Alteração diagnóstica 2.18

- Lê a interface documentada do kernel em \`/sys/fs/btrfs/<UUID>/devices\`
  e \`devinfo/<DEVID>\` para obter links de dispositivo e indicadores de
  presença do filesystem montado.
- Valida confinamento em \`/sys/devices\`, atributo \`dev\` e identidade via
  \`/sys/dev/block\`; exige quantidade coerente de links e registros devinfo.
- Só recupera uma topologia Btrfs quando todos os links são válidos, cada
  \`in_fs_metadata\` vale 1 e nenhum dispositivo está marcado como ausente.
  Dados sysfs incompletos, divergentes ou inacessíveis permanecem UNKNOWN.
- Adiciona contadores allowlisted de falhas sysfs Btrfs e de classe de
  filesystem para a montagem local que não resolve.
- Nenhum UUID, nome de dispositivo, caminho ou conteúdo bruto é gravado.

## Testes

Cobrem recuperação de alias /dev ausente com sysfs completo, bloqueio quando
o kernel marca dispositivo missing, symlink fora de \`/sys/devices\`,
divergência de identidade e classificação de filesystem sem ecoar valores
desconhecidos.

## Estado

A alteração é somente diagnóstica/read-only. A CI desta revisão ainda precisa
ser executada; depois será publicado um handoff final com \`NEXT.sh\` para
uma nova coleta read-only.

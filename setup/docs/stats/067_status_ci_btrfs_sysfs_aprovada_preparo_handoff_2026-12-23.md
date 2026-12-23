# 067 — CI aprovada para correlação Btrfs/sysfs e preparo da terceira coleta

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** \`main\`.  
**Commit corrigido:** \`532b77bf56f9d15c766b4ee33f932cd5a8df6415\`.  
**Commit de implementação:** \`a5d7cd3b110500f0d3dfbe1420fe5bb88a5d773b\`.  
**Workflow:** CI #185 (\`51408665010\`).

## Resultado da validação

- Python 3.12: 466 testes aprovados.
- Python 3.14: 466 testes aprovados.
- \`compileall\`: PASS.
- Sintaxe de todos os scripts Bash mantidos no projeto: PASS.
- \`NEXT.sh\`: ausente durante esta etapa.

A CI #184 havia encontrado uma única falha na fixture preexistente
\`test_btrfs_parser_requires_every_device_path\`: dois caminhos simulados
retornavam o mesmo major/minor. A fixture foi corrigida para representar
duas identidades distintas; o código de produção permaneceu inalterado
nessa correção. A CI #185 aprovou a suíte completa em ambos os runtimes.

## Próxima coleta

O próximo handoff executará exclusivamente
\`setup/tools/info/018_diagnosticar_capacidade_io_readonly.py\`, como usuário
normal e sem sudo. O relatório 022 incluirá:
- classe allowlisted do filesystem da montagem local não resolvida;
- motivos de leitura da interface sysfs Btrfs;
- contagem de links \`devices\` validados;
- contagem de diretórios \`devinfo\`, dispositivos missing e recuperações
  feitas por sysfs.

A recuperação de backing só ocorrerá se a visão do kernel estiver completa,
confinada em \`/sys/devices\`, coerente com os atributos \`dev\`, com contagem
compatível e nenhum dispositivo marcado como ausente. Qualquer divergência
mantém a topologia INCOMPLETE/UNKNOWN.

## Limites

Não habilitar BFQ/IOCost, não alterar scheduler, controladores cgroup,
IOAccounting, IOWeight, unidades, slices, catálogo ou política. O próximo
\`NEXT.sh\` será adicionado em commit separado e será o último commit antes
de solicitar a coleta.

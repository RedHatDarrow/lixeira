# 064 — CI aprovada e preparação do terceiro handoff de capacidade de I/O

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** \`main\`.  
**Commit de código validado:** \`96d1aa72c4162324ab7087eed2020eb4f178d66c\`.  
**Workflow:** CI #180 (\`51404288449\`).

## Resultado da validação

- Python 3.12: 461 testes aprovados.
- Python 3.14: 461 testes aprovados.
- \`compileall\`: PASS.
- Sintaxe do \`NEXT.sh\`, quando presente: PASS; nesta revisão de código, o arquivo permaneceu ausente.
- Sintaxe de todos os scripts Bash mantidos no projeto: PASS.

A CI #179 havia detectado uma recursão em \`empty_mountinfo_stats()\`. A
correção foi registrada no status 063, protegida por teste específico e
aprovada integralmente pela CI #180.

## Próximo handoff

O próximo comando host será apenas a execução do coletor
\`setup/tools/info/018_diagnosticar_capacidade_io_readonly.py\`, como usuário
normal e sem sudo. O script gera um novo relatório sanitizado 022 com os
buckets fixos de motivo para resolução sysfs e validação Btrfs.

O \`NEXT.sh\` será adicionado em commit separado e será o último commit antes
de solicitar a coleta. Nenhum commit será feito após esse handoff até que o
relatório seja sincronizado e revisado.

## Limites

Não habilitar BFQ/IOCost, não alterar scheduler, controladores cgroup,
IOAccounting, IOWeight, unidades, slices, catálogo ou política. A coleta é
somente leitura; UNKNOWN permanece distinto de UNSUPPORTED.

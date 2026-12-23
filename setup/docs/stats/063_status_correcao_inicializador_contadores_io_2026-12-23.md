# 063 — Correção do inicializador dos contadores de capacidade de I/O

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** \`main\`.  
**Commit-base:** \`0c82e3a08e7b910cae73e156c15dfa39c5bfa7e1\`.  
**CI que identificou a falha:** workflow #179 (\`51404005815\`).

## Falha observada

A primeira CI da revisão 062 compilou os fontes e validou a sintaxe Bash, mas
a suíte falhou nos dois ambientes Python. Os cinco testes afetados chamavam
\`empty_mountinfo_stats()\`; uma substituição textual havia trocado o corpo
do inicializador por uma chamada recursiva à própria função.

## Correção

- Restaurado o dicionário-base literal do inicializador \`empty_mountinfo_stats()\`.
- Mantida a inicialização zero dos buckets allowlisted.
- Acrescentado teste direto que verifica que os dois inicializadores retornam
  somente contadores zerados e incluem as chaves de motivo esperadas.
- \`empty_btrfs_stats()\` foi inspecionada e já continha o dicionário-base
  correto; não precisou de alteração.

## Limites

A correção é exclusivamente diagnóstica. Não altera o significado de
SUPPORTED, AVAILABLE_INACTIVE, UNSUPPORTED, PARTIAL ou UNKNOWN, não modifica
políticas/valores de I/O e não executa coleta no host. O \`NEXT.sh\` continua
ausente até que a CI completa desta correção seja aprovada.

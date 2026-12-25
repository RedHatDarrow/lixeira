# 010 — Handoff do diagnóstico de PSI de I/O global e por unidade

**Data:** 24/12/2026  
**Implementação:** commit 716b142f5d01797046326ce228d197f2679dc745  
**CI:** #228 — concluída com sucesso.

## Validação automatizada

A execução GitHub Actions #228 aprovou:
- Python 3.12: 513 testes.
- Python 3.14: 513 testes.
- compileall: PASS.
- Bash syntax: PASS.

Os testes novos cobrem leitura de PSI global, buckets de disponibilidade,
validação de duração/intervalo, aliases de cgroup, conflitos de grupo,
deltas/reset, marcadores voluntários, interrupção antecipada e sanitização
sem nomes de unidade ou caminhos.

## Handoff host

NEXT.sh valida que PROJETO resolve para setup/ e executa somente o coletor
021, como usuário comum, sem sudo, com terminal interativo. A execução foi
fixada em 600 segundos (10 minutos), com intervalo de 10 segundos.

O coletor compara PSI global em /proc/pressure, PSI I/O nas seis slices
e PSI I/O dos cgroups das unidades ativas catalogadas. Nomes/IDs/paths
permanecem em memória. O relatório agregado esperado é
log/info/025_diagnosticar_psi_io_unidades_<timestamp>.txt.

Marcadores voluntários no terminal: 0 normal, 1 pequeno atraso,
2 lentidão perceptível, 3 travamento severo; q encerra cedo. Somente
código, tempo e índice da amostra são preservados; texto livre é descartado.

Nenhuma coleta host foi executada nesta etapa. NEXT.sh é o último commit
antes da intervenção do usuário. Não publicar commits até receber e
analisar o relatório 025.

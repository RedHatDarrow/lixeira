# 003 — Janela configurável do coletor runtime 016

**Data:** 24/12/2026 (America/Sao_Paulo)  
**Branch/base:** `main` / `77f330698a0d6818b90e06a6f38c0d697764dbeb`  
**Tipo:** melhoria de observabilidade; nenhuma alteração de política ou configuração host.

## Diagnóstico

O coletor `016_auditar_runtime_politica_apps_readonly.py` já fazia duas
varreduras de unidades e calculava deltas somente quando
`InvocationID` e `ControlGroup` permaneciam iguais. Também já registrava
`total_delta_usec` dos contadores cumulativos PSI. A limitação restante
era a janela de snapshots cgroup, codificada de forma fixa em 60 segundos.

## Implementação

- Adicionada opção CLI `--duration-seconds SECONDS`.
- Padrão: 300 segundos (cinco minutos).
- Limite mínimo: 60 segundos; máximo: 1800 segundos (30 minutos).
- Valores fora do intervalo, não inteiros e valores booleanos fornecidos
  diretamente à API `collect()` são rejeitados antes de qualquer consulta
  ao host.
- O relatório continua distinguindo alvo solicitado, janela efetiva
  (`sample_window_ms`) e envelope das varreduras de unidades
  (`unit_sample_window_ms`).
- Deltas PSI já existentes foram preservados e explicitamente cobertos
  pelo teste de renderização; nenhuma métrica foi duplicada.

## Escopo e segurança

A alteração limita-se ao coletor 016, seus testes e documentação.
Não muda catálogo TOML, drop-ins, slices, controladores, pesos, unidades,
cgroups, configuração persistente/runtime ou política de OOMD.
A execução continua read-only e requer usuário normal. Não cria carga
artificial nem inicia operações ou aplicativos.

## Validação e próximo passo

A CI #219 (`51692130094`) concluiu com sucesso em Python 3.12 e 3.14:
489 testes aprovados em cada versão, `compileall` e sintaxe Bash PASS.
Nenhuma coleta host foi realizada nesta etapa. O próximo commit publica
somente o handoff final `NEXT.sh`, que executará a janela padrão de 300
segundos. Não haverá commits enquanto a execução host e o relatório
estiverem pendentes.

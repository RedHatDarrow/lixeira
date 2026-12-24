# 074 — Janela ampliada de amostragem do coletor runtime 016

**Data:** 24/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Base:** `b3976ee30371b421945a3361dccfc124d28ead98`.  
**Coletor:** `tools/info/016_auditar_runtime_politica_apps_readonly.py`.  
**Testes:** `tests/test_info_collector_016.py`.  
**Estado:** implementação e documentação preparadas; CI e coleta host pendentes.

## Motivo

A janela anterior era fixa em 3 segundos. Embora útil para confirmar
propriedades e produzir deltas básicos, é curta para uma avaliação inicial
de atividade durante uso representativo do desktop. O plano de continuidade
da SPEC já previa uma amostragem mais longa e alertava para não inferir
desempenho sustentado a partir de janelas pequenas.

## Alteração

- A espera entre snapshots cgroup passa a ter alvo fixo de 60 segundos.
- O relatório passa a apresentar `sample_target_seconds` e mantém
  `sample_window_ms` como duração efetiva, incluindo o tempo de leitura dos
  snapshots.
- Se a coleta não iniciar a janela, o alvo é reportado como zero.
- O teste do relatório usa uma janela de 60.000 ms e confirma a exibição do
  alvo; um teste dedicado protege a constante de 60 segundos.

## Semântica

Os deltas de `cpu.stat`, `io.stat`, `memory.events`,
`memory.events.local` e contadores allowlisted de `memory.stat` cobrem os
dois extremos da janela. `memory.current`, swap corrente e médias PSI são
fotografias. O total PSI permanece cumulativo. A consulta de unidades e
OOMD é feita depois da janela e não representa monitoramento contínuo.

A coleta deve ser executada durante uso cotidiano representativo, sem criar
carga artificial, iniciar aplicativos ou transferências apenas para produzir
métricas. Um intervalo de 60 segundos continua sendo observação, não
benchmark nem prova de desempenho sustentado.

## Salvaguardas

Somente o coletor 016, testes e documentação são alterados. Não há escrita em
cgroups, alteração de unidades, políticas, catálogo, drop-ins, slices,
controladores, pesos ou configuração host. `NEXT.sh` permanece ausente
durante implementação e CI. Após a aprovação, será publicado como commit
isolado final para executar somente a coleta read-only.

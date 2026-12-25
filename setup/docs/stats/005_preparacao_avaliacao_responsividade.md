# Preparação da avaliação observacional de responsividade

**Data:** 24/12/2026  
**Estado:** implementação preparada; CI e handoff host pendentes.

## Motivação

A coleta runtime de cinco minutos registrada em 004 confirmou alinhamento
estrutural, ausência de eventos OOM e atividade relevante de reclaim/refault,
mas comparou somente dois extremos da janela. Ela não permite saber se picos
curtos de pressão coincidiram com momentos em que a interface pareceu lenta.
O próximo passo é observacional e não autoriza mudanças em MemoryLow, OOMD,
IOWeight, IOAccounting, BFQ/IOCost, controladores ou catálogo.

## Implementação preparada

O novo coletor tools/info/020_observar_responsividade_readonly.py amostra
seis grupos fixos: ROOT, SESSION, APP, APP_GRAPHICAL, APP_INTERACTIVE e
SESSION_GRAPHICAL. O padrão é uma janela de 900 segundos com intervalo de
10 segundos; limites de duração são 300–1800 segundos e de intervalo
5–30 segundos.

A cada amostra lê memory.current, memory.swap.current, memory.events,
memory.events.local, memory.stat, memory.pressure, cpu.stat, cpu.pressure,
io.pressure e io.stat. Usa a leitura cgroup nofollow existente do coletor
016, com a allowlist ampliada apenas para io.pressure. O coletor 016 não
passa a ler esse arquivo. O relatório 024 contém uma linha temporal por
grupo, gauges, médias PSI, estados de leitura e deltas de contadores entre
amostras consecutivas.

Marcadores voluntários do terminal: 0 normal, 1 pequeno atraso, 2 lentidão
perceptível, 3 travamento severo; q encerra a coleta. O relatório preserva
somente o número, o tempo transcorrido e o índice da última amostra. Texto
livre é descartado; não há captura global de teclado nem enumeração de
processos. Os caminhos concretos das slices permanecem apenas em memória.

O coletor verifica slices, ancestrais MemoryLow e topologia OOMD antes e
depois da janela. O resultado COMPLETE indica apenas amostragem concluída
e verificações estruturais alinhadas. Não é benchmark, não mede FPS, frame
time ou latência objetiva e não prova causalidade entre pressão e percepção.
Métricas hierárquicas de pais/filhos podem se sobrepor; estados MISSING/
UNAVAILABLE/INVALID não são zeros.

## Limites e próximo passo

A CI e o handoff host ainda não foram executados nesta revisão. Depois da
CI, NEXT.sh será publicado em commit isolado como último commit antes da
intervenção do usuário. A coleta deverá ocorrer durante uso normal e
representativo, sem carga artificial nem abertura/início de aplicações
somente para produzir métricas. Nenhuma configuração host foi alterada.

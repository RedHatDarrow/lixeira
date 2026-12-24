# 076 — Resultado da janela ampliada de runtime no host

**Data:** 24/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Relatório:** `log/info/020_auditar_runtime_politica_apps_20261224T165439_050807Z.txt`.  
**Commit que sincronizou o relatório:** `f3be53c1e3f67ae70bf8f5c248b030cd56a1d6a2`.  
**CI do relatório:** #203 (`51629325760`), sucesso.

## Janela e pré-condições

- `sample_target_seconds: 60`.
- `sample_window_ms: 60014` (60,014 segundos efetivos).
- User manager READY; catálogo PASS; cgroup v2 READY; raiz do cgroup do usuário READY.
- `RESULTADO_GLOBAL: PASS`.
- CI #203: 471 testes em Python 3.12 e 471 em Python 3.14; `compileall` e verificações Bash PASS.

## Política, unidades e OOMD

As seis slices e os três ancestrais system-manager foram classificados como
ALIGNED. Topologia OOMD EXPECTED, com um monitor de pressão de memória e
nenhum monitor de swap. Não houve falhas de consulta nem divergências de
política.

A fotografia contou quatro scopes ativos reconhecidos e uma scope em
estado FAILED, além de 14 serviços ativos reconhecidos e cinco inativos.
Duas scopes permaneceram não classificadas. O relatório descarta identidades;
não é possível atribuir a scope falha ou as não classificadas a um aplicativo.
Nenhum padrão ou regra foi criado.

## Telemetria observada

- `memory.current` e `cpu.stat`: PASS em todas as 18 unidades ativas.
- `io.stat`: MISSING em 18/18 unidades ativas; isso é compatível com a
  interrupção de propagação do controlador IO já documentada e não significa
  ausência de I/O.
- `memory.events.high/max/oom/oom_kill`: deltas zero nas slices.
- `memory.events.low`: contador hierárquico aumentou em root (117),
  session (39) e app (78); o contador local app-interactive registrou 10.
  Os valores hierárquicos de ancestrais incluem descendentes e não devem ser
  somados. O evento low indica reclaim sob pressão apesar da proteção low,
  mas não prova sozinho erro de configuração.
- Médias de memória PSI: 0.0 nas médias reportadas. CPU PSI some avg10/avg60
  chegou a 0.19/0.05 no root/app.
- Houve incrementos de pgscan/pgsteal e workingset refault, principalmente
  em app-graphical. Esses campos são contadores de páginas cumulativos e
  também têm sobreposição entre ancestrais/descendentes.

## Interpretação e limites

O PASS valida as pré-condições, consultas e propriedades previstas; não
significa disponibilidade de todas as métricas opcionais nem prova
desempenho sustentado. A amostra não é benchmark e não mede latência
percebida. Não há evidência suficiente para alterar MemoryLow, OOMD,
IOWeight, controladores, catálogo, drop-ins ou política.

A coleta preservou privacidade e não alterou configuração persistente ou
runtime, cgroups, unidades ou propriedades; não executou daemon-reload,
instalação, rollback, recovery, start/stop/restart ou set-property.

## Encerramento e próxima etapa

O NEXT.sh que executou o coletor foi consumido e removido neste commit.
A próxima investigação é a auditoria read-only de KIO durante transferência
real do Dolphin. Ela deverá observar o próprio processo Dolphin e possíveis
workers externos separadamente; a execução local `file://` pode estar
dentro do processo Dolphin, portanto ausência de um `kioworker` separado
não prova ausência de trabalho KIO. Não iniciar nem controlar transferências
pelo coletor, não alterar políticas e não presumir enforcement de IOWeight
neste host.

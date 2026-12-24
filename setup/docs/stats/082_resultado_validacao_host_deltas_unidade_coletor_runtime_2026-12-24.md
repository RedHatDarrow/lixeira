# 082 — Resultado host da telemetria por unidade do coletor runtime 016

**Data:** 24/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Coletor:** `tools/info/016_auditar_runtime_politica_apps_readonly.py`.  
**Relatório:** `log/info/020_auditar_runtime_politica_apps_20261224T223252_443310Z.txt`.  
**Implementação:** `0282e15698e6a2c61fa00e57919de97de370a184`.  
**Handoff:** `5d5d7d31e14ae5b416b87dab52041748c18ad569`.  
**Sincronização do relatório:** `4612d3d17b03234acadee4180da545b9213a02b3`.  
**CI:** #214 (handoff) e #215 (relatório sincronizado), ambas PASS.

## Janela e estado das varreduras

A coleta foi executada em uso normal, sem carga artificial, pelo handoff que invocava somente o coletor 016 como usuário normal. O relatório registra:

- janela-alvo de 60 s e `sample_window_ms=60011`;
- envelope das duas varreduras de unidades `unit_sample_window_ms=60262`;
- `scope_baseline_scan=PASS`;
- `service_baseline_scan=PASS`;
- `scope_scan=PASS`;
- `service_scan=PASS`;
- `unit_metric_interval_state=PASS`.

Os nomes acima são os nomes efetivamente emitidos pelo coletor. Algumas descrições do handoff anterior citavam prefixos diferentes (`unit_baseline_scope_scan`, `unit_baseline_service_scan`, `unit_baseline_scan` e `unit_scan`); essas formas não correspondem às chaves do relatório. Os READMEs e a SPEC foram corrigidos neste fechamento. Os registros históricos 080 e 081 foram preservados sem reescrita.

## Pareamento e cobertura

Foram observadas quatro unidades scope ativas e doze unidades service ativas. Todas as 16 unidades ativas foram pareadas entre as duas varreduras pela identidade de execução e pelo `ControlGroup`:

- `interval_units_before=16`, `interval_units_after=16` e `interval_units_paired=16`;
- unidades novas: 0;
- unidades encerradas: 0;
- unidades recriadas: 0;
- identidades não verificadas: 0;
- mudança de grupo: 0;
- resets de contadores: 0.

Os deltas de `memory.current` e de uso de CPU foram calculados para 16/16 unidades pareadas. Os deltas de throttling de CPU ficaram disponíveis em quatro unidades e indisponíveis em doze; indisponibilidade não deve ser interpretada como ausência de throttling.

A cobertura de I/O foi parcial e explicitamente representada: `io.stat` passou em 4/16 unidades e ficou `MISSING` em 12/16. Os quatro grupos com leitura disponível foram os grupos interativos; as unidades gráficas e de sessão sem accounting disponível não receberam delta fictício. Nos grupos com leitura disponível, foram registrados 1.536.000 bytes e 375 operações de escrita agregadas; os contadores por unidade não devem ser somados às métricas das slices/ancestrais, que podem incluir os mesmos descendentes. A leitura ausente não foi convertida em zero.

## Política, pressão e limites da observação

`RESULTADO_GLOBAL: PASS`. As verificações de pré-condição, catálogo, cgroup v2, varreduras, políticas de slices/unidades e topologia OOMD passaram ou permaneceram alinhadas. OOMD retornou `EXPECTED`, com um monitor de memória e nenhum monitor de swap. Não houve incremento de eventos `oom` ou `oom_kill`. O contador agregado `memory.events.low` do ancestral de usuário aumentou em 3.213 durante a janela; contadores de reclaim/refault também avançaram. Esses são sinais de atividade de memória sob a janela observada, não uma medição de responsividade nem prova de regressão/performance.

O snapshot runtime registrou `scope_unclassified_total=4`. Assim como na auditoria 012 anterior, as identidades não aparecem no relatório e não há base para atribuir essas quatro unidades a aplicativos. A investigação de scopes não classificados e a observação específica de Ghostty/Firefox continuam pendentes e deliberadamente não foram iniciadas nesta etapa.

## Privacidade e efeito no host

O relatório confirma que nomes de unidades, IDs dinâmicos, PIDs, caminhos de cgroup, dispositivos, nomes/argumentos de processos, conteúdo bruto de systemd/cgroup e ambiente não foram escritos. Também confirma que nenhum comando de manager root/system, instalação, rollback, recovery, daemon-reload ou controle de unidade foi tentado. Nenhuma configuração persistente/runtime, unidade, cgroup, controlador, scheduler, catálogo ou política foi alterada.

Com a coleta revisada, não há outra ação necessária no host para este item. Portanto, `NEXT.sh` foi removido antes do commit de encerramento, conforme o protocolo da raiz.

## Próximo passo

Com a melhoria e a validação host dos deltas por unidade concluídas, o próximo trabalho recomendado é a avaliação de desempenho descrita na seção 16.4 da SPEC: observação mais longa de PSI, `memory.events`, reclaim/refault e swap, associada à localização efetiva dos processos e à avaliação prática de responsividade durante uso simultâneo de aplicativos. Isso deve permanecer separado de benchmark artificial e de qualquer alteração de política. A investigação dos quatro scopes sem identidade continua adiada; não criar regras genéricas.

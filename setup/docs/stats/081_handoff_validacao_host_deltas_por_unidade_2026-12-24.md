# 081 — Handoff de validação host dos deltas por unidade

**Data:** 24/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit de implementação:** `0282e15698e6a2c61fa00e57919de97de370a184`.  
**CI:** [run #213](https://github.com/RedHatDarrow/lixeira/actions/runs/51677386437) — PASS em Python 3.12 e 3.14, compileall e sintaxe Bash.

## Handoff publicado

O `NEXT.sh` da raiz executa exclusivamente
`setup/tools/info/016_auditar_runtime_politica_apps_readonly.py`. Ele:

- recusa execução como root/sudo;
- confirma que `PROJETO` resolve para `setup/`;
- verifica o arquivo regular do coletor;
- não instala, altera, recarrega ou controla unidades/cgroups;
- não executa sudo, Polkit, daemon-reload ou comandos de configuração.

## O que a coleta deve validar

Use o desktop em atividade normal, sem carga artificial. A janela alvo continua em 60 segundos; a duração-envelope de consulta por unidade aparece em `unit_sample_window_ms`.

O relatório esperado é um novo
`setup/log/info/020_auditar_runtime_politica_apps_<timestamp>.txt`.
Após a execução, revisar:

- `unit_baseline_scope_scan` e `unit_baseline_service_scan`;
- `scope_scan`, `service_scan` e `unit_metric_interval_state`;
- `interval_units_new`, `interval_units_ended`, `interval_units_recreated` e `interval_units_identity_unverified`;
- deltas por grupo de CPU, throttling, memória corrente e I/O;
- estados de leitura, especialmente `io_delta_unavailable`/leituras MISSING.

Os deltas só são calculados quando a unidade mantém o mesmo `ControlGroup` e `InvocationID`. Os identificadores são usados apenas em memória e não aparecem no relatório. Ausências nunca são transformadas em zero. Não somar os deltas de unidades com os de slices/ancestrais.

## Estado e sincronização

Nenhuma política, catálogo, unidade, cgroup, controlador, scheduler, IOWeight ou configuração host foi alterada. Este é o último commit antes da execução no host; não publicar commits adicionais até que o relatório seja sincronizado e revisado.

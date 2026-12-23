# 045 — Melhoria da telemetria do coletor runtime

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**HEAD de base:** `69200134226ca1d83c569fa756ee282e9beaf5af`.  
**Etapa:** granularidade das leituras por unidade e ampliação da telemetria cgroup v2.

## Objetivo

Executar a pendência de telemetria do plano de continuidade da SPEC 2.02 antes de qualquer nova investigação de scopes/KIO. Esta etapa altera somente o coletor read-only 016, seus testes e a documentação; não altera o catálogo ou políticas instaladas.

## Implementação

- O agregador por grupo mantém `cgroup_read_failed` como total de leituras não PASS, mas acrescenta contadores separados para `memory.current`, `cpu.stat` e `io.stat`.
- Cada métrica/unidade é classificada em buckets fixos: PASS, MISSING, UNAVAILABLE, INVALID, UNSAFE e OTHER. Falha de parser também é INVALID, não sucesso.
- O parser allowlisted de `memory.events` passa a expor `low`.
- `memory.stat` passa a ser lido por descritor seguro e analisado apenas para `pgscan`, `pgsteal`, variantes kswapd/direct e `workingset_refault_anon/file`. Chaves futuras/desconhecidas são descartadas.
- CPU PSI, eventos `low`, métricas de reclaim/refault e seus estados de leitura são apresentados para slices e ancestrais amostrados.
- Os deltas só são produzidos quando os dois snapshots contêm contadores válidos; ausência não é convertida em zero.
- Testes novos cobrem parser de memory.stat, bucketização, resultados individuais por unidade, contadores `memory.events.low`, renderização PSI/reclaim e preservação da sanitização.

## Arquivos alterados

- `tools/info/016_auditar_runtime_politica_apps_readonly.py`
- `tests/test_info_collector_016.py`
- `docs/SPEC.md` (versão 2.03 e plano de continuidade)
- `docs/README.md`
- `docs/README-python-setup.md`
- `tools/info/README.md`
- `log/info/README.md`

## Salvaguardas

- Nenhum nome de unidade, PID, caminho cgroup, identificador de dispositivo, valor de ambiente ou saída bruta entra no relatório.
- O coletor continua somente leitura: não chama instaladores, status/dry-run das fases, daemon-reload, Polkit, sudo ou controle de unidades.
- `data/app-policy.toml`, drop-ins, slices e políticas do host não foram alterados.
- Não há necessidade de coleta/comando no host nesta etapa; `NEXT.sh` permanece ausente.
- A coleta runtime da versão revisada fica para depois da CI aprovada e será objeto de um handoff separado, se necessário.

## Validação

- A validação GitHub Actions deste commit será verificada após o push.
- Nenhuma execução no host foi feita ou solicitada.

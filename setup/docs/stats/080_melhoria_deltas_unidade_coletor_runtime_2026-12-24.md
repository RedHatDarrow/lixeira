# 080 — Melhoria de deltas por unidade no coletor runtime 016

**Data:** 24/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Base:** `c7ea829759f94cd26d8becc6995aecece81824bf`.  
**Etapa:** amostragem de contadores cgroup por unidade em duas pontas da janela runtime.

## Motivação

A versão anterior consultava unidades somente depois da janela de 60 segundos e registrava totais cumulativos de CPU/I/O por unidade. Esses valores não isolavam a atividade ocorrida durante a janela e podiam refletir uso histórico do cgroup. A melhoria calcula deltas de intervalo sem confundir execuções diferentes.

## Implementação

- O coletor faz uma varredura allowlisted de scopes/serviços antes da janela e outra após a janela.
- O pareamento exige mesmo nome interno da unidade, mesmo `ControlGroup` e mesmo `InvocationID`. O identificador é usado somente em memória e nunca escrito no relatório.
- Unidades novas, encerradas, recriadas, com grupo alterado ou sem identidade verificável são classificadas separadamente; não geram deltas.
- São calculados deltas de `memory.current`, `cpu.stat` (uso e throttling) e `io.stat` (bytes e operações).
- Contadores que diminuem são classificados como reset; leituras ausentes/inválidas permanecem indisponíveis. Nenhuma ausência é convertida em zero.
- O relatório preserva os agregados cumulativos existentes e acrescenta campos de delta por grupo, estados de scan inicial/final e `unit_sample_window_ms`.

## Salvaguardas

- A coleta continua sem processos, argumentos, PIDs, caminhos, nomes de unidades ou InvocationIDs no relatório.
- Os nomes das unidades e InvocationIDs existem somente em memória para pareamento.
- Deltas por unidade não devem ser somados aos deltas de slices/ancestrais, pois métricas de cgroups pais podem incluir descendentes.
- `RESULTADO_GLOBAL` continua avaliando política/topologia; a cobertura de deltas por unidade é declarada separadamente por `unit_metric_interval_state`.
- Nenhuma configuração, unidade, cgroup, controlador, scheduler, catálogo ou política do host é alterada. `NEXT.sh` permanece ausente até a validação CI.

## Arquivos alterados

- `tools/info/016_auditar_runtime_politica_apps_readonly.py`
- `tests/test_info_collector_016.py`
- `docs/SPEC.md`
- `docs/README-python-setup.md`
- `tools/info/README.md`
- `log/info/README.md`
- `docs/stats/080_melhoria_deltas_unidade_coletor_runtime_2026-12-24.md`

## Validação

A CI do commit desta implementação deve executar os testes completos em Python 3.12 e 3.14, compileall e sintaxe Bash. A validação no host permanece pendente e só será solicitada após CI aprovada, em handoff separado com `NEXT.sh` como último commit.

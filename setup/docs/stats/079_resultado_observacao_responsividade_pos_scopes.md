# 079 — Resultado da observação de responsividade pós-regra genérica

**Data:** 30/12/2026. **Branch:** main.  
**Relatório host:** `log/info/024_observar_responsividade_20261230T172848_535206Z.txt`.  
**Handoff de origem:** `078_handoff_observacao_responsividade_pos_scopes.md`.

## Execução e integridade

A coleta pelo coletor read-only 020 concluiu a janela prevista de 900 segundos, com intervalo de 10 segundos, 91 ciclos, seis grupos fixos e zero intervalos perdidos. O resultado foi COMPLETE/DURATION_REACHED. As validações de política e alinhamento passaram antes e depois da janela.

O relatório contém somente agregados por grupo/cgroup, sem nomes de processos/unidades, PIDs, caminhos, argumentos ou identificadores dinâmicos. A coleta não iniciou, parou ou controlou processos/unidades e não alterou configurações, políticas, cgroups ou controladores.

## Resultado observado

- **CPU:** PSI baixa ou nula nos grupos amostrados. Não foram observados deltas de throttling.
- **Memória:** PSI nula ou residual; nenhum incremento em `memory.events` (low/high/max/oom/oom_kill), nem deltas relevantes de pgscan, pgsteal ou workingset refault.
- **I/O:** PSI persistentemente elevada em `app.slice` e, sobretudo, em `app-interactive.slice`; também elevada no grupo raiz. APP_GRAPHICAL, SESSION e SESSION_GRAPHICAL permaneceram baixas ou nulas.
- **Contadores:** os deltas são agregados e hierárquicos. APP é descendente de ROOT e APP_INTERACTIVE/APP_GRAPHICAL são descendentes de APP; não somar pais e filhos nem interpretar os valores como cargas independentes. A ausência de `io.stat` em uma amostra é MISSING, nunca zero.
- **Experiência percebida:** nenhum marcador 0–3 foi registrado. Não há evidência subjetiva para afirmar que a interface esteve responsiva ou lenta durante a janela.

## Interpretação e decisão

A janela não mostrou evidência de pressão de CPU ou memória que justifique alterar pesos, MemoryLow ou política OOMD. A PSI elevada de I/O é uma observação consistente, mas não identifica processo causador nem prova impacto perceptível. Sem balanceamento proporcional de I/O efetivamente disponível neste host, não há base para ajustar IOWeight ou ativar controladores como reação a esses números. A intenção de IOWeight permanece condicional/portável para sistemas compatíveis.

A instalação da regra genérica `app-*.scope` permanece validada pelos registros 018/019/013 e pela auditoria 027; esta observação não apontou motivo para revisá-la.

## Fechamento do handoff

O handoff 078 foi consumido. Como não existe nova ação de coleta ou comando host pendente, `NEXT.sh` foi removido antes deste commit, conforme o README raiz. `SPEC.md` não foi alterado porque nenhuma regra normativa do projeto mudou.

A CI do commit que sincronizou o relatório 024 é a execução #355: jobs Python 3.12 e Python 3.14 concluídos com sucesso, incluindo validação Bash, compilação dos fontes Python e suíte completa.

## Próxima etapa recomendada

Não fazer tuning a partir desta fotografia. A próxima etapa deve sair da trilha de I/O e definir um objetivo verificável para a política de CPU/memória — preferencialmente planejar primeiro um ensaio controlado, limitado e abortável para validar o comportamento de MemoryLow/OOMD sob pressão de memória, com critérios de segurança e interrupção explícitos. Nenhuma carga artificial foi executada nesta etapa.

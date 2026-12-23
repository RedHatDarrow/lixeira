# 043 — Resultado da auditoria runtime da política de aplicativos

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Coletor:** `tools/info/016_auditar_runtime_politica_apps_readonly.py`.  
**Etapa:** revisão das evidências pós-instalação da fase 09.

## Relatórios analisados

- `020_auditar_runtime_politica_apps_20261223T063705_298976Z.txt` — coleta às 03:37:05 BRT.
- `020_auditar_runtime_politica_apps_20261223T073128_636142Z.txt` — coleta às 04:31:28 BRT; referência principal por ser a mais recente.

Ambas as execuções registraram `RESULTADO_GLOBAL: PASS`, pré-condições READY, catálogo PASS, cgroup v2 READY, janela de amostragem de aproximadamente 3 segundos e nenhum erro de consulta às unidades.

## Conclusão e decisão

**Não há evidência que justifique alterar `data/app-policy.toml`, o matcher da fase 08, as slices ou os drop-ins instalados.** As propriedades efetivas consultadas estão alinhadas com a política aprovada. Todas as unidades reconhecidas pelo catálogo tiveram política alinhada; não foram encontradas unidades falhas, divergências ou políticas não verificadas.

O resultado PASS valida a correspondência das propriedades e da topologia observadas durante a coleta. Não é um benchmark de desempenho nem prova de comportamento sob pressão sustentada.

## Política efetiva

- `user.slice`, `user-UID.slice` e `user@UID.service`: MemoryLow de 4 GiB, propriedade systemd e cgroup alinhados.
- `session.slice` e `session-graphical.slice`: MemoryLow de 1 GiB, alinhado.
- `app.slice`: MemoryLow de 2 GiB e configuração OOMD esperada.
- `app-graphical.slice` e `app-interactive.slice`: MemoryLow de 1 GiB cada, alinhado.
- `app-interactive.slice`: CPUWeight e IOWeight de 300, refletidos no cgroup.
- Topologia OOMD: um monitor de pressão de memória na árvore do usuário e nenhum monitor de swap, conforme esperado.

O relatório mostra `slice_root_memory_low_property_bytes: 0` para a unidade raiz `-.slice`, mas `memory.low` do cgroup em 4 GiB. Isso é esperado: a unidade raiz não possui uma atribuição explícita própria no contrato do coletor; a proteção chega pela hierarquia ancestral já configurada. O coletor também verifica separadamente os três ancestrais do system manager.

**MemoryLow não é limite máximo de consumo.** É proteção relativa durante a recuperação de memória: unidades protegidas tendem a sofrer menos reclaim do que unidades sem proteção, mas ainda podem perder memória em situações extremas. Portanto, os valores atuais de `memory.current` na casa de dezenas de GiB não representam estouro de um teto de 4 GiB. A documentação do systemd descreve `MemoryLow` como proteção mais fraca que ainda permite reclaim para evitar OOM.  
Referência: [systemd.resource-control — MemoryLow](https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control).

## Evidências de runtime

Nas duas janelas amostradas:

- swap corrente igual a zero nas slices observadas;
- deltas de `memory.events` e `memory.events.local` iguais a zero para high, max, oom e oom_kill;
- PSI de memória reportado em zero;
- períodos de throttling de CPU iguais a zero;
- sem falhas nas consultas das propriedades de slices ou ancestrais.

Esses zeros descrevem somente a janela curta de cada coleta. Não demonstram ausência histórica de pressão nem garantem como o sistema se comportará durante carga intensa.

## Unidades e catálogo

Na coleta mais recente, todos os grupos reconhecidos ficaram alinhados:

- scopes: 2 gráficos e 3 interativos, todos ativos e alinhados;
- serviços: 11 gráficos (6 ativos e 5 inativos), 3 interativos ativos e 2 da sessão gráfica ativos; todos alinhados, sem falhas ou divergências.

A fotografia anterior tinha um scope gráfico e dez serviços gráficos; a mais recente encontrou dois scopes gráficos e onze serviços gráficos. A variação de unidades carregadas entre as coletas não produziu divergência de política.

O contador `scope_unclassified_total` caiu de 3 para 2. Os nomes foram intencionalmente descartados pelo coletor, então essa contagem isolada não permite determinar a finalidade dessas unidades. **Não adicionar padrões genéricos ao catálogo com base apenas nesse número.** Uma regra nova exigiria identificação sanitizada e evidência específica da unidade e do destino correto.

## Limitação da telemetria por unidade

Na coleta mais recente, `cgroup_read_failed` soma 16 falhas nos agregados por unidade — uma por unidade ativa — enquanto `memory_current_units` corresponde à contagem de unidades ativas em cada grupo. O código incrementa esse contador quando falha a leitura de qualquer um destes três arquivos por unidade: `memory.current`, `cpu.stat` ou `io.stat`. O relatório não preserva a identidade do arquivo que falhou.

Assim, a leitura de memória por unidade está completa, mas a saída agregada não permite determinar se as falhas restantes ocorreram em `cpu.stat`, `io.stat` ou em ambos. Os totais de I/O por unidade iguais a zero não devem ser tratados como prova de ausência de I/O. Os pesos de I/O configurados nas slices foram verificados, mas a atribuição de I/O a cada unidade não ficou demonstrada por esta coleta. O contador de falhas por unidade é diagnóstico e não participa da condição `RESULTADO_GLOBAL` do coletor; por isso PASS não significa cobertura integral de todos os contadores opcionais.

Se a medição de I/O por aplicativo se tornar necessária, a próxima auditoria deve separar os estados de leitura por arquivo, mantendo agregação e anonimização. Não se justifica, contudo, alterar a política instalada por causa desta limitação de observabilidade.

## Integridade e encerramento

Os dois relatórios confirmam:

- nenhuma configuração persistente ou runtime alterada;
- nenhuma unidade iniciada, parada, reiniciada ou modificada;
- nenhum daemon-reload, install, rollback ou recovery executado pela auditoria;
- dados privados e identificadores dinâmicos omitidos.

A auditoria pós-instalação está concluída. Como não há outra ação necessária no host nesta etapa, o `NEXT.sh` consumido pelo handoff foi removido do repositório. Não houve alteração no catálogo ou nas políticas, nem mudança arquitetural que exija atualizar a SPEC 2.01.

## Próximo passo recomendado

Manter a política atual. Uma validação de desempenho deve ser uma etapa separada, com observação mais longa durante uso representativo do desktop. Caso a prioridade de I/O por unidade precise ser comprovada, primeiro melhorar a granularidade sanitizada dos estados de leitura do coletor; não presumir atividade zero a partir dos totais incompletos desta execução.

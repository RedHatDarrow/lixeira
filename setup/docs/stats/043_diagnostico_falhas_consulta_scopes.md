# 043 — Diagnóstico dos scopes cuja consulta de política falhou

**Data:** 29/12/2026 (America/Sao_Paulo)  
**Base:** `main`, `7987547d37561970c51f08fa938619252ab9021f`.  
**Relatório analisado:** `027_auditar_scopes_process_cgroups_20261229T232614_640381Z.txt`.

## Evidência que motivou a revisão

A coleta registrou cinco scopes desconhecidos, quatro consultas concluídas e uma falha. Como o relatório sanitizado só expunha `scope_query_failed_total=1`, não era possível distinguir uma corrida de estado (unidade encerrada entre enumeração e consulta), falha de comando, propriedades inesperadas ou divergência de identidade. A saída terminal exibia apenas as consultas concluídas, omitindo justamente a unidade cuja consulta falhou.

## Correção preparada

O coletor 023 classifica falhas por códigos fixos: nome de unidade inválido, timeout, erro de execução do comando, limite de saída, código de saída não zero, propriedades inválidas, ID divergente e unidade que já não está ativa. O terminal local passa a exibir o nome validado da unidade e o código fixo correspondente, sem saída bruta. O relatório 027 contém somente contagens desses motivos; nunca persiste o identificador nem detalhes de systemctl.

Scopes com ControlGroup inválido também passam a aparecer na visão local como `CONTROL_GROUP_INVALID`, mantendo Slice/ManagedOOMPreference já consultadas para análise agregada; não entram na correlação /proc. Falhas sem nome validável continuam apenas como contagens, sem ecoar dados arbitrários.

A agregação de política ignora candidatos cuja consulta não forneceu propriedades confiáveis; consultas completas com ControlGroup inválido ainda contribuem para a distribuição de Slice/OOM, separadas da associação de processos. Estados MISSING/UNAVAILABLE/INVALID não são convertidos em zero.

## Salvaguardas

O coletor segue read-only. Não lê texto bruto de erro de systemctl no relatório, não registra nome de unidade, PID, starttime, ControlGroup, UID, command line ou ambiente. Não inicia/encerra processos/unidades, não controla cgroups, não modifica drop-ins, catálogo, propriedades, slices, pesos, controladores ou políticas; não usa sudo/Polkit/daemon-reload.

## Validação e próximo passo

Testes adicionados cobrem a classificação de timeouts/erros/limite de saída/código de saída, a exposição local do nome da unidade com motivo fixo, a exclusão de consultas falhas dos buckets de política e a ausência de nome/saída bruta no relatório. A CI desta implementação ainda está pendente. Depois da CI e sincronização documental aprovadas, publicar um NEXT.sh isolado para repetir a coleta read-only 023 em estado normal, sem fechar AppManager, Desktop Plus ou serviços auxiliares.

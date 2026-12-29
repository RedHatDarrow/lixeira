# 044 — Relatório autossuficiente para scopes não classificados

**Data:** 29/12/2026 (America/Sao_Paulo)  
**Base:** `main`, `1447b80ee06a1a3df09d8eb7c229b551032d4ffc`.  
**Coleta analisada:** `log/info/027_auditar_scopes_process_cgroups_20261229T232614_640381Z.txt`.  
**CI da revisão anterior:** #295 (`52637625936`), 564 testes em Python 3.12 e 564 em Python 3.14; compileall e Bash PASS.

## Resultado host e lacuna

A coleta observou 10 scopes ativos, quatro reconhecidos e cinco não classificados. Quatro consultas de propriedades/cgroup passaram e uma falhou. Os dois scopes com prefixo `app-` consultados estavam fora de `app-graphical.slice`; todos os quatro candidatos consultados tinham OOM preference `none`. Cinco processos foram associados a quatro scopes, sem falhas de leitura ou mudanças de identidade/cgroup no /proc. O resultado foi `REVIEW_REQUIRED`.

A revisão anterior passou a mostrar o identificador exato e motivo de falha apenas no terminal. Isso ainda transferia ao usuário a obrigação de copiar uma informação que o próprio coletor deveria fornecer pelo relatório sincronizado. Essa exigência foi removida nesta etapa.

## Implementação

Cada candidato é agora representado no relatório por um ordinal local à execução (`scope_candidate_01`, etc.) e por categorias fixas:
- família: `APP_MANAGER_RUNTIME`, `APP_MANAGER_FUSE_RUNTIME`, `DESKTOP_PLUS`, `TMUX_SPAWN`, ou categorias genéricas `APP_OTHER`, `URUNTIME_OTHER`, `TMUX_OTHER`, `OTHER`;
- classe de prefixo: `APP`, `URUNTIME`, `TMUX` ou `OTHER`;
- estado da consulta: código fixo (`READY`, `COMMAND_NONZERO_EXIT`, `COMMAND_TIMEOUT`, `PROPERTIES_INVALID`, `NOT_ACTIVE`, etc.);
- Slice e OOM em buckets allowlisted;
- quantidade de processos comprovadamente associados naquela fotografia.

O relatório vincula todos esses campos ao mesmo ordinal. Para scopes do AppManager, as categorias estáticas distinguem o runtime principal e o runtime FUSE sem gravar nome completo, identificador numérico, PID ou caminho. Desktop Plus e tmux também recebem categorias fixas. Prefixos não reconhecidos permanecem genéricos; não há inferência por semelhança.

A visão de terminal foi removida do fluxo de coleta e os dados `comm` deixaram de ser lidos. **Não é necessário nem esperado copiar/transcrever saída do terminal**: o relatório 027 sozinho contém a evidência necessária para identificar a classe do candidato cuja consulta falhou e comparar as políticas dos restantes.

## Privacidade e segurança

Nenhum nome dinâmico de unidade ou processo, PID/starttime, caminho de cgroup, UID, comm, argv, ambiente, valor arbitrário de Slice/OOM ou saída bruta de systemctl é persistido. Os ordinais só têm significado dentro do respectivo relatório. As categorias de família derivam de uma allowlist estática e não carregam sufixos dinâmicos.

A coleta permanece read-only. Não inicia/encerra processos ou unidades, não altera slices, cgroups, propriedades, drop-ins, catálogo, controladores, políticas ou configuração; não executa `daemon-reload`, sudo ou Polkit.

## Próximo passo

A CI da implementação desta etapa ainda precisa ser executada. Depois da aprovação, sincronizar um novo `NEXT.sh` isolado para executar apenas o coletor 023 no ambiente normal. O usuário deverá enviar somente o relatório 027 sincronizado; não haverá solicitação de saída de terminal. Não fechar AppManager, Desktop Plus ou serviços auxiliares. A prova mutável `002_validar_dropin_app_scope.py` continua proibida até que todos os scopes e políticas sejam compreendidos e preservados com segurança.

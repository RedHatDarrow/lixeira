# 041 — Coleta da política efetiva de scopes não classificados

**Data:** 29/12/2026 (America/Sao_Paulo)  
**Base:** `main`, `28bccbd1a19b28c31f68d480d8eec6a2aace59e7`.  
**Tipo:** ampliação de diagnóstico read-only; nenhum estado do host foi alterado.

## Lacuna corrigida

O coletor 023 correlacionava scopes desconhecidos com processos por `ControlGroup`, mas consultava apenas `Id`, `ActiveState` e `ControlGroup`. Assim, não informava a política efetiva de unidade que poderia ser afetada pela regra genérica `app-.scope`. A auditoria 012 consultava `Slice` e `ManagedOOMPreference`, mas somente para famílias reconhecidas pela allowlist; a prova 002 mostrava os detalhes dos bloqueadores apenas em uma saída terminal transitória.

## Implementação

O coletor 023 passa a consultar, para cada scope ativo não classificado, a identidade/atividade, `ControlGroup`, `Slice` efetiva e `ManagedOOMPreference` efetiva.

O terminal local exibe a identidade da unidade, a Slice validada, a preferência OOM e os rótulos `comm` sanitizados. O relatório 027 persiste somente buckets fixos das slices conhecidas e das preferências OOM (`NONE`, `AVOID`, `OMIT`, `OTHER`, `UNSET`, `UNAVAILABLE`), além de contagens agregadas dos scopes com prefixo `app-`. Valores desconhecidos de Slice são mostrados como bucket `OTHER` no relatório; uma Slice sintaticamente válida pode aparecer apenas no terminal local.

A comparação agregada `app_prefix` indica quantos scopes `app-*` estão atualmente em `app-graphical.slice`/preferência `none`, em outra política ou com propriedades indisponíveis. Isso descreve o estado observado; não afirma que a regra genérica de scopes esteja instalada, nem substitui os overrides explícitos de exceções.

Propriedades de política ausentes não são tratadas como zero: os buckets ficam `UNAVAILABLE`, e o resultado global exige revisão. A correlação de processos continua limitada à conta efetiva, caminhos cgroup exatos por componentes e estabilidade PID/starttime.

## Privacidade e segurança

Nenhum nome dinâmico de unidade, valor arbitrário de Slice, valor OOM desconhecido, PID, starttime, caminho de cgroup, UID, command line ou ambiente é persistido. A exibição dos detalhes é exclusivamente local; relatórios antigos não são alterados.

O coletor continua read-only: não inicia/encerra processos ou unidades, não move cgroups, não altera propriedades, drop-ins, catálogo, controladores ou políticas; não executa `daemon-reload`, sudo ou Polkit.

## Validação e handoff

A primeira CI encontrou uma asserção de fixture inconsistente com o nome de unidade `tmux-spawn-*`, que não pertence ao prefixo `app-*`. A fixture foi corrigida para usar um scope app-* desconhecido; a CI #290 está em andamento. Após CI aprovada, publicar `NEXT.sh` isolado como último commit para executar somente `tools/info/023_auditar_scopes_process_cgroups_readonly.py`. A coleta deve ocorrer com o ambiente normal em funcionamento; não fechar AppManager, launchers ou serviços auxiliares e não alterar configurações. O relatório sanitizado será a base para decidir o tratamento dos scopes ativos antes de repetir a prova temporária `app-.scope`.


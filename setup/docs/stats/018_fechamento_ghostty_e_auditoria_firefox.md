# 018 — Encerramento da instalação Ghostty e preparação da auditoria Firefox

**Data:** 28/12/2026 (America/Sao_Paulo)  
**Base:** commit `37a2bf3ccfa2fef8145c60169655c8eac5517af2`  
**Relatórios host:** preflight 018, instalação 019 e auditoria 013 gerados em 29/12/2026 UTC.

## Resultado do handoff Ghostty

A primeira execução foi concluída corretamente:

- 22:42:23 — preflight 018: PASS; catálogo com 11 aplicações/seis regras de scope; plano CREATE=1, KEEP=13, UPDATE=1, REMOVE=0.
- 22:42:24 — instalação 019: PASS; gate READY; uma chamada `sync --install`, exit code 0; daemon-reload confirmado; journal COMMITTED; 14 drop-ins EXACT, nenhum ausente ou alterado.
- 22:42:55 — auditoria 013 após reabertura: PASS; um scope Ghostty ativo, explícito e alinhado em `app-interactive.slice`, com preferência OOM AVOID.

A fotografia pós-reabertura também confirmou um scope Kitty e Kando alinhados em APP_INTERACTIVE/AVOID, e Vivaldi e Chromium alinhados em APP_GRAPHICAL/NONE. Dolphin teve zero scopes e um serviço alinhado. O serviço Ghostty não estava carregado nessa fotografia; isso não invalida a confirmação do scope.

## Execuções repetidas e proteção

Foram sincronizados dois preflights adicionais, às 22:43:57 e 22:44:18. Ambos tiveram status e dry-run PASS, mas o plano já era CREATE=0, KEEP=15, UPDATE=0, REMOVE=0; o contrato esperado deixou de corresponder e o resultado foi REVIEW_REQUIRED. O NEXT.sh usa `set -e`, portanto terminou em cada preflight sem chegar ao instalador.

Os dois relatórios declaram que instalação/rollback não foram tentados, daemon-reload/controle de unidade não foram tentados e nenhuma configuração persistente/runtime foi alterada. Assim, houve uma única instalação, não três. Os cinco relatórios originais foram preservados sem edição. O commit de sincronização dos relatórios é `37a2bf3ccfa2fef8145c60169655c8eac5517af2`; sua CI #239 passou em Python 3.12 e 3.14.

## Firefox: próxima coleta read-only

A auditoria systemd 012 encontrou zero scopes e zero serviços Firefox allowlisted. Isso não prova ausência de processo nem permite inferir identidade dos scopes não classificados.

Foi preparado o coletor `022_auditar_firefox_proc_cgroups_readonly.py`. Ele faz uma fotografia de /proc, considera somente processos do usuário atual com `comm` exatamente `firefox` ou `firefox-bin` e lê somente `comm`, `stat` e `cgroup`. Faz checagem da identidade PID/starttime antes/depois e classifica a hierarquia de cgroups em buckets fixos.

O relatório `026_auditar_firefox_proc_cgroups_<timestamp>.txt` contém apenas estados, contagens e buckets fixos; não registra nomes de processos/unidades, PIDs, PPIDs, starttimes, caminhos de cgroup, argumentos, ambiente ou executáveis. Para permitir identificar um padrão desconhecido sem persistir sua identidade, o nome exato da unidade associada é exibido apenas no terminal local durante a execução, sem PID ou caminho completo. Esse texto não é gravado no relatório.

Limites: a allowlist reconhece apenas `firefox` e `firefox-bin`; um comm diferente não será inferido. Zero matches significa apenas ausência de processo com esses nomes na fotografia. Nenhuma alteração no catálogo TOML é autorizada nesta etapa.

## Validação local e estado

Os oito testes novos passaram localmente em Python 3.13; compilação Python também passou. A CI completa e o handoff Firefox ainda devem ser publicados em etapas separadas. O NEXT.sh do handoff Ghostty deve ser removido no commit de encerramento; o próximo NEXT.sh será publicado somente após CI verde para a nova coleta.

# 054 — CI aprovada e handoff de instalação do scope AppManager

**Data:** 29/12/2026 (America/Sao_Paulo)  
**Base:** `main`, commit `2fbf0da1bb55e0baea889efe2cc3742c8ed2793f`.  
**CI:** #311, execução 52661405596.  
**Tipo:** validação automatizada e preparação da transação host.

## CI #311

https://github.com/RedHatDarrow/lixeira/actions/runs/52661405596

| Validação | Python 3.12 | Python 3.14 |
|---|---:|---:|
| Suíte completa | 571 aprovados | 571 aprovados |
| compileall | PASS | PASS |
| Sintaxe Bash | PASS | PASS |

A CI #310 havia falhado em dois testes: um fixture de propriedades usava separadores de linha com escaping duplo e o preflight 014 ainda esperava os totais antigos do catálogo. Ambos foram corrigidos. O catálogo atual contém 12 aplicações, 7 regras de scope e 15 drop-ins desejados.

## Estado funcional

O catálogo registra somente `app-com.github.AppManager-.scope` no grupo `graphical`; o auditor 012 reconhece e verifica a família pelo matcher de produção. A regra genérica `app-.scope` continua inativa. Desktop Plus, TMUX e `uruntime-fuse-AppManager-*` não são abrangidos.

## Handoff host

O `NEXT.sh` isolado executará a sequência:

1. `python3 setup/src/08_app_policy.py sync --dry-run`
2. Somente se o dry-run terminar com código zero, `python3 setup/src/08_app_policy.py sync --install`
3. Somente se a transação terminar com sucesso, `python3 setup/tools/info/012_auditar_scopes_transitorios_readonly.py`

O `sync --install` usa a transação identity-v3 e pode executar daemon-reload do user manager. Um conflito de identidade ou destino não gerenciado deve bloquear o dry-run, impedindo a instalação. O auditor gera o relatório sanitizado `log/info/013_auditar_scopes_transitorios_<timestamp>.txt`.

Não reiniciar nem encerrar AppManager automaticamente. A unidade que já está carregada pode permanecer temporariamente em `app.slice` até a próxima inicialização; o auditor registrará a política efetiva e o alinhamento. O usuário deverá enviar somente o relatório 013. Nenhuma alteração host foi executada durante a CI.

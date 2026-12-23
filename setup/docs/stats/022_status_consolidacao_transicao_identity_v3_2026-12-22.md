# 022 — Consolidação da transição legacy→identity-v3

**Data:** 22/12/2026 (horário local do host; coleta registrada em UTC já no dia 23/12)  
**Base:** commit `935dbc94bcce98446a4bee2fcdb2997c3ce00cf6`, branch `main`.  
**Escopo:** reconhecer o resultado do handoff executado, alinhar a documentação ao estado real, corrigir o cabeçalho do transactor integrado e remover o `NEXT.sh` consumido.

## Evidência primária: relatório 017

O relatório `log/info/017_fase08_migracao_identity_20261223T010732_858059Z.txt` foi produzido pelo coletor 013 chamado ao final do `NEXT.sh`. O wrapper executa uma vez `src/08_app_policy.py sync --migrate-legacy`, preserva a saída da CLI apenas no terminal, passa ao coletor somente o código de saída e então realiza a pós-verificação read-only.

Resultado registrado:
- `migration_command_invoked: YES`; `migration_command_exit_code: 0`;
- `manifest_schema: IDENTITY_V3`;
- `identity_journal_state: COMMITTED`; metadados do journal identity-v3 `PASS`;
- `legacy_journal_metadata: ABSENT`;
- catálogo, estado privado, ancestry, modo/owner do diretório e metadados privados classificados como `PASS`;
- `sync --status: PASS`; `sync --dry-run: PASS`; `readonly_snapshot: PASS`;
- `RESULTADO_GLOBAL: MIGRATION_COMMITTED_AND_READONLY_VERIFIED`.

### Limites que permanecem explícitos

O mesmo relatório registra `identity_dry_run_plan: NOT_RUN` e `private_identity_capture: NOT_RUN`. Também deixa como `NOT_MEASURED_BY_POSTCHECK` se `IdentityMutationTransaction.apply` foi tentado e se o journal/estado privado mudou durante a migração. A confirmação TTY também não foi medida pelo pós-coletor. Esses itens não devem ser convertidos em PASS por inferência.

`identity_dry_run_plan: NOT_RUN` é distinto dos comandos CLI `sync --status` e `sync --dry-run`, que foram executados e passaram. A causa da falha histórica do relatório 014 permanece `NOT_RECONSTRUCTABLE_FROM_REPORT_014`.

## Consolidação feita no repositório

- SPEC atualizada para 1.80, com a seção 8.31, estado identity-v3 atual, histórico da transição e limites do relatório 017.
- Itens de continuidade sobre executar/revisar a migração foram encerrados; revisão de scopes permanece pendente e não foi feita alteração no catálogo TOML.
- `docs/README.md` e `docs/README-python-setup.md` alinhados ao resultado real e ao caráter do relatório como saída sanitizada do wrapper.
- Docstring de `src/setup_core/identity_mutation_transaction.py` corrigida: a transação está integrada à fase 08 e implementa rotação/handoff de gerações.
- `NEXT.sh` removido porque o handoff já foi consumido e nenhuma execução de host é necessária para esta consolidação.

## Não realizado

Nenhum comando foi executado no computador pelo processo de consolidação. Não houve `sync --migrate-legacy`, install, rollback, recover, systemd reload/controle, Polkit ou sudo nesta etapa. `data/app-policy.toml` e os drop-ins não foram alterados por esta consolidação. Os status 001–021 e os relatórios 014–017 foram preservados.

**Validação automatizada deste commit:** pendente da execução do workflow `Validate setup project`, disparado pelo push em `main`. O resultado será registrado em um novo status, sem editar este registro histórico.

## Próxima continuidade

A transição legacy→identity-v3 deixa de ser bloqueio. Retomar a revisão de scopes/serviços usando a fotografia do relatório 013, mantendo sem alteração os casos não confirmados (incluindo Chromium/Dolphin/KIO/Ghostty) até haver evidência específica. Não alterar o catálogo por mera inferência de nomes.

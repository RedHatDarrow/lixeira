# 014 — Resultado da auditoria Ghostty/Firefox e preparação da atualização do catálogo

**Data da coleta:** 28/12/2026 21:42:02 (America/Sao_Paulo) / 29/12/2026 00:42:02 UTC  
**Relatório:** `log/info/013_auditar_scopes_transitorios_20261229T004202_830468Z.txt`  
**Branch/base:** `main` / `72c1c9cf1fe9244a999a09e236665b47c1010c02`  
**Tipo:** auditoria host read-only e atualização versionada do mapeamento Ghostty.

## Resultado da coleta

As pré-condições passaram: user manager `READY`, catálogo `PASS`, enumerações de scopes/serviços `PASS`, sem falhas de consulta e `RESULTADO_GLOBAL: PASS`.

- Ghostty: cinco scopes ativos, todos em `app.slice`, com `ManagedOOMPreference=none`; os cinco eram não declarados no catálogo. O coletor reconheceu a família pelo padrão fixo `app-ghostty-surface-transient-[0-9]+.scope`.
- Serviço Ghostty: zero unidades do template conhecido carregadas nesta fotografia; a contagem zero não comprova ausência permanente.
- Firefox: zero scopes e zero serviços correspondentes aos padrões allowlisted. Isso não prova ausência do processo e não autoriza atribuir a Firefox os cinco scopes não classificados.
- Kitty (três scopes e um serviço), Vivaldi (um scope e um serviço), Chromium (um scope) e Kando (um scope) permaneceram alinhados. Dolphin teve zero scopes e um serviço ativo/alinhado.
- Cinco scopes fora da allowlist foram descartados individualmente; somente a contagem agregada foi preservada. Não é possível atribuí-los a Firefox ou a qualquer outra aplicação.

## Decisão técnica

O serviço Ghostty já pertence ao grupo `interactive`. A evidência de cinco scopes transitórios com prefixo idêntico permite registrar `app-ghostty-surface-transient-.scope` também em `interactive`. O drop-in gerado deve aplicar `Slice=app-interactive.slice` e `ManagedOOMPreference=avoid`, alinhando as duas formas de unidade sem alterar o mecanismo nativo de lançamento.

O matcher de produção aceita prefixos de scope delimitados por hífen. O preflight e o instalador foram atualizados para a nova geração do catálogo: 11 aplicações, seis regras de scope (incluindo Kando), 14 drop-ins desejados e plano incremental `CREATE=1, KEEP=13, UPDATE=1, REMOVE=0`. A regra nova é um CREATE; os 13 drop-ins existentes devem permanecer KEEP; o UPDATE separado é o manifesto identity-v3.

Firefox permanece sem nova regra. A auditoria não encontrou uma unidade allowlisted; é necessário descobrir sua unidade real por evidência futura, sem atribuir os scopes não classificados a ele.

## Estado desta etapa

A fonte TOML, matcher de teste, preflight, instalador e documentação foram preparados. O handoff de instalação depende da CI desta atualização; ainda não foi executado `sync --install`, não houve daemon-reload e nenhuma configuração do host foi modificada nesta etapa. Scopes Ghostty já carregados precisam ser fechados/reabertos após a sincronização para receber a nova slice/preferência; o instalador não move processos retroativamente.

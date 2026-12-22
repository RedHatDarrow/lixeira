# Status 018 — Diagnóstico da tentativa host malsucedida de migração legacy→identity-v3

**Data:** 22/12/2026  
**Branch:** main  
**HEAD analisado:** 7bdc5d5c9cd8c125ec23130c044bda272c562c1c  
**CI do HEAD analisado:** workflow #112 (run 51195895339), PASS.  
**Estado:** primeira tentativa de migração executada e recusada; diagnóstico read-only preparado; nova migração NÃO autorizada.

## 1. Evidência da tentativa

O relatório log/info/014_fase08_migracao_identity_20261222T231718_452563608Z.txt registra:

- legacy_migration_exit_code: 1;
- phase08_status_exit_code: NOT_RUN;
- phase08_dry_run_exit_code: NOT_RUN;
- catalogue_changed: NO;
- managed_dropins_rewritten: NO;
- systemd_reload_or_unit_control_attempted: NO;
- install_attempted: NO;
- rollback_attempted: NO;
- polkit_or_sudo_invoked: NO;
- RESULTADO_GLOBAL: FAIL.

A tentativa não foi bem-sucedida. O relatório não guardou a mensagem emitida pela CLI, logo não permite saber se o erro ocorreu no preflight, na confirmação/TTY, na transação ou na verificação posterior. Não inferir a causa nem repetir --migrate-legacy por tentativa e erro.

## 2. Diagnóstico preparado

Foi adicionado tools/info/013_diagnosticar_falha_migracao_legacy_readonly.py e oito testes unitários.

O coletor, executado como usuário normal, classifica:
- ancestry, owner e modo do diretório de estado privado;
- metadados de manifesto, journal legado e journal identity-v3;
- schema legado do manifesto (inclusive campos ausentes/desconhecidos);
- exatidão do estado legado em relação ao catálogo e aos drop-ins;
- captura das identidades dos arquivos privados e dos drop-ins;
- plano transacional esperado (KEEP dos drop-ins, UPDATE do manifesto, REMOVE do journal legado), somente por IdentityMutationTransaction.dry_run();
- estado dos modos somente leitura sync --status e sync --dry-run;
- snapshots dos caminhos relevantes antes/depois.

Mensagens, conteúdo/hash, caminhos reais, nomes/UID/GID, PIDs, ambiente e stdout/stderr são descartados. O relatório 015_fase08_diagnostico_falha_migracao_<timestamp>.txt contém somente códigos allowlisted, contagem esperada e estados de saída.

O coletor não solicita TTY/frase e não chama migração, apply, install, rollback, recover, systemd, Polkit ou sudo. Não altera catálogo, drop-ins, diretórios, manifesto ou journals. O novo NEXT.sh executa exclusivamente esse coletor.

## 3. Validação de código

- O código novo e os testes passaram em py_compile.
- Oito testes focados passaram (8/8) em harness isolado com fixtures e módulos auxiliares controlados.
- A CI do commit que contém o diagnóstico precisa passar em Python 3.12 e 3.14 antes da coleta host.

## 4. Ponto de parada e próximo passo

**Próxima ação:** executar ./NEXT.sh na raiz do repositório como usuário normal. Esse handoff é somente leitura; não digitar frase de migração, pois o script não a solicita.

Depois, publicar o relatório 015 no repositório e revisar todos os códigos. Se o preflight atual passar, isso apenas indica que o estado atual pode ser revisado para novo handoff. Não reconstrói a causa histórica e não autoriza automaticamente outra migração. Qualquer nova tentativa mutável deverá ter código/revisão e handoff separado, com confirmação explícita.

Enquanto o diagnóstico não for revisado:
- não alterar data/app-policy.toml;
- não executar sync --migrate-legacy, --install, --rollback ou recover;
- não adicionar regras de scopes;
- preservar os nove drop-ins e os journals existentes.

# Status 020 — Correção do falso bloqueio no agregador do diagnóstico Fase 08

**Data:** 22/12/2026  
**Branch:** main  
**Relatório analisado:** `log/info/015_fase08_diagnostico_falha_migracao_20261222T235524_802149Z.txt`  
**Estado:** relatório revisado; falso bloqueio identificado; correção/testes preparados; nova coleta read-only pendente.

## 1. Resultado do relatório 015

O relatório 015 confirmou:
- catálogo, ancestry, diretório privado e metadados do manifesto/journal: PASS;
- manifesto: `EXACT_LEGACY_SCHEMA`;
- estado legado exato: PASS;
- captura das identidades privadas e dos drop-ins: PASS;
- plano transacional com KEEP dos nove drop-ins, UPDATE do manifesto e REMOVE do journal legado: PASS;
- `sync --status`, `sync --dry-run` e snapshot: PASS;
- journal identity-v3 ausente, como esperado para o estado legado.

O relatório não registrou mutação: catálogo/drop-ins, estado privado e journal permaneceram inalterados; não houve apply, migração, install, rollback, systemd, Polkit ou sudo.

## 2. Causa do resultado BLOCKED

A revisão do código encontrou um erro no agregador do coletor 013. O conjunto `current_required` incluía `manifest_schema` e exigia que todos os valores fossem literalmente `PASS`. Porém, a classificação correta do manifesto legado é `EXACT_LEGACY_SCHEMA`. O schema era validado corretamente e o restante do preflight passava, mas a comparação final gerava falso `BLOCKED`.

Isso é uma falha de classificação do coletor, não evidência de drift ou corrupção do estado do host. A causa histórica da tentativa 014 continua não reconstruível.

## 3. Correção e regressões

A condição foi extraída para `classify_current_preflight()`. Agora:
- exige `manifest_schema == EXACT_LEGACY_SCHEMA` para considerar estado legado candidato à revisão;
- trata `IDENTITY_V3` como estado identity-v3 presente, não candidato à migração legacy;
- bloqueia schema desconhecido, drift, falha de captura/plano, metadados inseguros, falha de status/dry-run ou snapshot alterado.

Quatro novos testes cobrem a aceitação do schema legado exato, a não confusão com identity-v3, rejeição de schema desconhecido e falhas nos gates privados/read-only.

O prefixo do próximo relatório foi incrementado para `016_fase08_diagnostico_falha_migracao_<timestamp>.txt`. O relatório 015 não será editado nem sobrescrito.

## 4. Limites e próximo passo

Depois da CI em Python 3.12/3.14, o `NEXT.sh` será republicado como último commit e executará exclusivamente o coletor corrigido. A nova coleta repete somente inspeções por leitura, `IdentityMutationTransaction.dry_run()`, `sync --status` e `sync --dry-run`, e compara snapshots.

Não executar `sync --migrate-legacy`, `--install`, `--rollback` ou `recover`; não editar o TOML nem os drop-ins. Mesmo um novo preflight PASS só habilita revisão e preparação de um handoff mutável separado, com confirmação interativa explícita.

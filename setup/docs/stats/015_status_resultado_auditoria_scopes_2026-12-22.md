# Status 015 — Resultado da auditoria host de scopes transitórios

**Data:** 22/12/2026  
**Branch:** `main`  
**Handoff executado:** `0ab15d7685a4f6aa8f88215ab6e8ab16514baedc`  
**Commit do relatório:** `06941ade98e44c7a947ec732eb9c17a00b2f3044`  
**Relatório:** `log/info/013_auditar_scopes_transitorios_20261222T215216_217743Z.txt`  
**CI do commit do relatório:** workflow #108 (`51179399570`), PASS.  
**Estado:** auditoria concluída; catálogo inalterado; mudança de política bloqueada até transição segura do estado legado.

## 1. Resultado global e qualidade da coleta

- user manager environment: READY.
- catalogue validation: PASS.
- scope scan: PASS; zero consultas falhas.
- service scan: PASS; zero consultas falhas.
- RESULTADO_GLOBAL: PASS.

O PASS confirma que o coletor completou as enumerações/consultas e conseguiu sanitizar o resultado. Não significa que todas as unidades estejam alinhadas à política do catálogo.

## 2. Scopes

| Família | Quantidade/estado | Slice observado | ManagedOOMPreference | Catálogo |
|---|---:|---|---|---|
| Kitty | 3 ativos | app-interactive.slice | none (3) | não declarados |
| Vivaldi | 1 ativo | app.slice | none (1) | não declarado |
| Chromium | 1 ativo | app.slice | none (1) | não declarado |
| Kando | 1 ativo | app-interactive.slice | avoid (1) | explícito, alinhado |
| Dolphin | 0 | — | — | não observado |
| Ghostty | 0 | — | — | não observado |
| Firefox | 0 | — | — | não observado |
| Rofi | 0 | — | — | não observado |

Quatro scopes fora da allowlist foram descartados individualmente; somente `scope_unclassified_total=4` foi preservado. Seus nomes não podem ser recuperados do relatório e não devem ser inferidos.

## 3. Serviços

Três serviços allowlisted foram observados, todos ativos e alinhados:
- Kitty: 1, regra explícita, interactive/avoid.
- Vivaldi: 1, regra default de serviços `app-*.service`, graphical/none.
- Kando: 1, regra explícita, interactive/avoid.

Nenhuma consulta individual falhou. Não foram observados serviços allowlisted de Dolphin, Ghostty, Chromium, Firefox ou Rofi.

## 4. Interpretação e candidatos (não aplicados)

1. **Kitty:** os três scopes filhos já estão em `app-interactive.slice`, mas o valor local é `none`; a unidade principal está explicitamente em interactive/avoid. Candidato: prefixo `kitty-.scope` no grupo interactive, caso a revisão confirme que todos os scopes que compartilham esse namespace são processos filhos do Kitty.
2. **Vivaldi:** o scope está em `app.slice`, enquanto o serviço está corretamente em `app-graphical.slice` pelo grupo default. Candidato: `app-com.vivaldi.Vivaldi-.scope` em graphical.
3. **Chromium:** um scope está em `app.slice`, sem regra. O coletor reconhece quatro variantes da família e não registra qual foi encontrada. Antes de cadastrar uma regra, criar observação sanitizada de variante (enum fixo, sem nome/PID) ou decidir conscientemente cobrir todas as variantes suportadas em graphical.
4. **Dolphin/Ghostty:** não apareceram nesta fotografia, embora existam observações históricas. Manter as lacunas; não gerar workloads artificiais. O worker KIO de transferência não foi confirmado.
5. **Firefox/Rofi:** nenhum scope/service allowlisted carregado nesta fotografia. Contagem zero não prova ausência histórica.

Kando está alinhado e não requer alteração com base neste relatório.

## 5. Bloqueio transacional da fase 08

O host permanece em estado legado content-only, com `last-transaction.json` presente e journal identity-v3 ausente (evidência do relatório 011/012 da fase 08). O caminho `_legacy_state_is_exact()` exige o hash atual do catálogo, o conjunto exato de caminhos gerenciados, manifest e payloads idênticos. Quando o TOML muda, o hash/conjunto esperado deixa de corresponder: `sync --dry-run` e `sync --install` recusam migração/update, enquanto rollback legado continua indisponível por falta de inode.

Por isso, **`data/app-policy.toml` e os drop-ins permanecem inalterados**. O próximo trabalho é projetar e testar um procedimento explícito, identity-safe e recuperável para transição legacy→identity-v3. Esse procedimento não pode adotar arquivos automaticamente apenas por igualdade de conteúdo. Qualquer mecanismo de reancoragem precisa declarar a confiança atribuída à identidade atual, enumerar o risco de substituição externa indistinguível no legado, ser opt-in/confirmado pelo usuário, guardar rollback/recovery e falhar fechado em qualquer divergência. Nenhuma execução no host está autorizada nesta etapa.

## 6. Segurança e fechamento do handoff

Não houve install, rollback, daemon-reload, start/stop/restart, set-property, Polkit, sudo, alterações de drop-ins ou mudanças no catálogo. O único artefato gerado no host foi este relatório sanitizado.

Como a coleta terminou e não há outro comando host pendente nesta etapa, o commit de documentação remove `NEXT.sh` da raiz. Não deixar um entrypoint de coleta obsoleto no repositório.

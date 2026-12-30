# 059 — Diagnóstico granular da verificação dos guards app-*.scope

**Data:** 30/12/2026 (America/Sao_Paulo)  
**Base:** `main`, commit `6aa17f3a20ad51f099a3e13c5809170d0dcd0b31`.  
**Tipo:** diagnóstico da prova temporária; nenhuma política de produção ou catálogo foi alterado.

## Evidência que motivou a etapa

O relatório `028_validar_dropin_generico_app_scope_20261230T032309_881086Z.txt` concluiu com FAIL em `existing_app_scope_guards_loaded` depois do primeiro `daemon-reload`. O snapshot inicial e a criação dos três guards passaram. A ferramenta limpou os drop-ins/diretórios temporários, recarregou o user manager e confirmou a preservação dos scopes existentes e do drop-in OOMD da fase 06.

O erro anterior, `EXISTING_APP_SCOPE_GUARD_NOT_EFFECTIVE`, não diferenciava uma consulta systemd falha, mudança das propriedades efetivas, ausência de `DropInPaths`, caminho não listado ou caminho representado de forma diferente. Os testes cobriam o predicado booleano, mas não demonstravam qual dimensão falhou na execução host. Portanto, a causa técnica ainda não está determinada.

## Alteração preparada

A prova 002 passa a produzir contadores agregados e códigos fixos para as dimensões:
- consultas de propriedades bem-sucedidas ou falhas;
- divergências de identidade, estado ativo, Slice e ManagedOOMPreference;
- campo `DropInPaths` indisponível;
- caminho completo esperado presente/ausente;
- nome de arquivo do guard observado sob outro caminho.

O nome da unidade, caminho, nome dinâmico do arquivo, valores de política e saída bruta continuam somente em memória. O relatório conserva apenas contagens. O código de erro distingue consulta, divergência de propriedades, campo indisponível, caminho ausente, caminho ainda carregado na limpeza e diferença de representação entre caminho exato e nome do arquivo.

A prova mantém o comportamento fail-closed: nenhuma divergência passa a ser aceita. A fase funcional da regra genérica, override interactive e controle não-app só será executada depois de todos os guards confirmados. A verificação pós-limpeza continua exigindo a ausência dos guards.

## Testes e validação

Foram acrescentadas regressões para ausência de caminho, divergência de propriedades, mesmo nome de arquivo sob outro caminho, falha de consulta e sanitização dos contadores do relatório. A CI desta revisão e a nova coleta host ainda estão pendentes neste registro.

## Estado e próximo passo

- A regra genérica de produção `app-.scope` continua inativa.
- `data/app-policy.toml`, fase 08 e unidades ativas do host não foram alterados por esta etapa.
- O NEXT.sh consumido pela coleta 028 anterior deve ser removido no commit de revisão.
- Após CI aprovada, publicar um novo NEXT.sh isolado que execute exclusivamente a prova 002 atualizada. O novo relatório 028 deverá identificar a dimensão exata do bloqueio sem expor identidades.
- Não implementar a regra de produção até que a prova host retorne PASS integral.

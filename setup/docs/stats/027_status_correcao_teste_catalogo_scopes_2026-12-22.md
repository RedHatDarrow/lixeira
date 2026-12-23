# 027 — Correção de expectativa do teste de scopes

**Data:** 22/12/2026 (America/Sao_Paulo).  
**Commit analisado:** `8aeb25744163c33531df8cac53325ab8deba5ee6`.  
**CI inicial:** [workflow #129 — run 51223422819](https://github.com/RedHatDarrow/lixeira/actions/runs/51223422819).

## Resultado da primeira CI do catálogo atualizado

Ambos os jobs (Python 3.12 e 3.14) falharam em um único teste, com 379 testes executados em cada versão. Compilação Python, sintaxe Bash e validação de entrypoint passaram.

O único erro foi a expectativa do teste `test_catalogue_expectation_uses_production_pattern_matcher`: ele ainda esperava que `app-org.kde.dolphin-...` fosse `UNDECLARED`. Depois do cadastro aprovado do prefixo Dolphin, o matcher de produção corretamente o classifica como `EXPLICIT / APP_INTERACTIVE / AVOID`.

## Correção

O teste passa a usar nomes sintéticos de validação e verifica cinco casos: Kando, Dolphin, Kitty, Vivaldi e Chromium. As quatro novas regras de scope são avaliadas pelo matcher real e esperadas nos grupos interactive/graphical correspondentes. Não houve alteração no código de produção, no TOML ou na decisão de política neste commit de correção.

## Estado

- A falha de CI é uma asserção histórica desatualizada, não uma falha do matcher ou da política.
- O novo reteste CI está pendente.
- O relatório host de scopes já foi consumido.
- O `NEXT.sh` antigo, que apenas repetia a auditoria concluída, foi removido.
- Nenhum drop-in, slice, propriedade runtime ou unidade foi alterado.
- A validação host `sync --status`/`sync --dry-run` ainda será preparada por coletor dedicado, após CI aprovada.

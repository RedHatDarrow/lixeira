# 040 — Correção das consultas do system manager na auditoria runtime

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Base:** `d69e4200aaac89578a41ca04a4064143683e51b1`.  
**CI anterior:** [workflow #51258456391](https://github.com/RedHatDarrow/lixeira/actions/runs/51258456391).

## Diagnóstico

A segunda CI passou na compilação, mas encontrou uma falha no teste de
renderização: o fixture ainda não fornecia `system_ancestors`, novo argumento
obrigatório do relatório. A revisão de código também identificou uma expressão
regular excessivamente escapada em `system_show_argv()`, que rejeitaria nomes
válidos de unidades como `user.slice`.

## Correções

- Expressão regular corrigida para validar corretamente `.slice` e
  `.service`.
- Novo teste simula as três consultas system manager e confirma que usam
  `systemctl show` sem `--user`, classificando os três limites de 4 GiB.
- Fixture do relatório atualizado com os três ancestrais, mantendo a asserção
  de que nenhum caminho ou UID chega ao texto final.

## Estado

A hierarquia observada permanece 4 GiB no system manager e 1 GiB nas slices
de sessão. Nenhuma coleta host foi executada; nenhuma configuração, unidade,
drop-in ou cgroup foi alterado. A CI corrigida ainda está pendente e
`NEXT.sh` permanece ausente.

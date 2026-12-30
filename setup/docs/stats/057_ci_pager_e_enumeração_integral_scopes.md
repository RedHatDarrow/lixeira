# 057 — Enumeração integral de nomes de scopes na prova genérica

**Data:** 30/12/2026 (America/Sao_Paulo)  
**Base:** `main`, commit `88a7ea0344c90bc643d72c8caf5f60eb18ef1259`.

## CI #315

A CI #315 (execução `52669349588`) aprovou a correção `--no-pager` e a regressão correspondente:
- Python 3.12: **576 testes aprovados**.
- Python 3.14: **576 testes aprovados**.
- `compileall`: PASS.
- Sintaxe Bash: PASS.

## Revisão adicional

A enumeração dos scopes ativos passa a usar `systemctl --user list-units --type=scope --state=active --full --no-pager --plain --no-legend`. A opção `--full` evita que nomes extensos sejam abreviados na saída capturada, o que poderia deixar unidades fora do snapshot e sem guard. A regressão verifica as duas opções.

Nenhuma política de produção, catálogo ou configuração do host foi alterada. CI desta revisão pendente; `NEXT.sh` permanece ausente.

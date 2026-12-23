# 037 — CI aprovada da aposentadoria dos instaladores Bash

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Commit validado:** `c6de3cf56bb1d6d45f4850ecfaeecd9bb7817738`.  
**GitHub Actions:** [workflow #51255630239](https://github.com/RedHatDarrow/lixeira/actions/runs/51255630239).

## Resultado

<badge>PASS</badge> Os dois jobs da matriz foram concluídos com sucesso:

- Python 3.12: 405 testes aprovados.
- Python 3.14: 405 testes aprovados.
- `compileall`: PASS nos dois ambientes.
- `bash -n` em todos os arquivos `.sh` retidos: PASS.

A suíte incluiu as regressões que garantem que o antigo instalador Bash da
fase 06 falha fechado sem argumentos e com `--install`, e que o runner rejeita
etapas shell no registry.

## Encerramento

A aposentadoria dos instaladores Bash está validada pela CI. Permanecem no
projeto apenas stubs de compatibilidade nos caminhos antigos e scripts Bash
independentes (operação Btrfs isolada e diagnósticos), todos fora do runner.

Nenhuma fase de instalação foi executada pela CI. Nenhum comando foi executado
no computador do usuário; as políticas instaladas permanecem intactas.
`NEXT.sh` permanece ausente e não há ação pendente no host.

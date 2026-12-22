# Registro de andamento 057 — CI aprovada para os testes iniciais da fase 08

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit de testes corrigidos:** `2169860002821aae8c52e6c5af725b667b87927e`  
**Workflow:** `50970112841` — sucesso

## 1. Matriz CI

A execução final do GitHub Actions concluiu com sucesso os jobs:

- Python 3.12: **228 testes — OK**.
- Python 3.14: **228 testes — OK**.
- `compileall`: PASS em ambos os ambientes.
- Validação condicional do `NEXT.sh`: PASS (entrypoint ausente, como esperado).
- Sintaxe do stub Bash da fase 07: PASS.

A primeira execução `50969825469` falhou em duas asserções devido a fixtures de padrões sem o sufixo obrigatório `.service`. O registro 056 documenta a causa. A correção foi limitada aos dados de teste; a segunda execução confirma que a suíte passa nas duas versões Python.

## 2. Cobertura da fase 08 validada

Os 18 testes da nova `tests/test_phase08.py` exercitam catálogo real, Kando, padrões válidos/inválidos, sobreposição e ambiguidade, precedência, geração de regras, aplicações pendentes, round-trip TOML, rejeição de symlink/traversal, conflitos com arquivos existentes e classificação exata do drop-in legado.

Essa aprovação cobre a camada determinística do catálogo e do planejamento de regras. Não valida ainda escrita, locks, journal, identidade de inode, recovery, reload systemd ou rollback. A fase 08 não foi executada no host e nenhum arquivo de catálogo/política foi alterado.

## 3. Continuidade

O próximo trabalho é projetar e testar a transação completa CREATE/KEEP/UPDATE/REMOVE com identidade dos objetos antes/depois, snapshots e rollback condicional. Em paralelo, separar status/dry-run da criação de diretório/lock sem introduzir uma corrida contra a instalação. Não usar a `IdentityFileTransaction` CREATE/KEEP-only como substituta direta.

**Estado:** primeira camada de testes da fase 08 validada na matriz CI; implementação de produção ainda sem alterações; transação e ciclo de leitura estrita permanecem pendentes; nenhuma ação de host necessária.

---

**Fim do registro 057.**

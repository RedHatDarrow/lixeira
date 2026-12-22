# Registro de andamento 056 — correção dos fixtures de prefixo da fase 08

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `44bee2199b4d5190beaefeeeab5a8b4445712bc9`  
**CI inicial:** `50969825469` — falha em ambos os ambientes

## 1. Resultado da primeira matriz

A primeira CI após a inclusão de `tests/test_phase08.py` executou **228 testes** em Python 3.12 e 3.14. Compilação de fontes, validação dos entrypoints e sintaxe Bash passaram. Duas asserções novas falharam:

- `test_catalogue_accepts_hierarchical_dash_prefix_rules`;
- `test_catalogue_rejects_ambiguous_template_and_prefix_overlap`.

A causa não estava no código de produção: três padrões de prefixo foram escritos nos fixtures sem o sufixo completo `.service`. O validador do catálogo corretamente rejeitou as strings como nomes de unidade incompletos.

## 2. Correção

Os fixtures foram corrigidos para usar `app-kde-.service`, `app-kde-dolphin-.service` e `app-hypr-.service`. A alteração não modifica `src/08_app_policy.py`, a política TOML, as regras geradas ou qualquer configuração do host.

## 3. Próxima validação

Reexecutar a matriz CI Python 3.12/3.14. Se aprovada, a suíte inicial será considerada validada apenas para catálogo, padrões, precedência, geração de regras, conflitos existentes, caminhos e compatibilidade exata do Kando. Os testes de transação, journal, recovery e rollback continuam pendentes e não devem ser inferidos desta aprovação.

**Estado:** fixtures corrigidos; CI de confirmação pendente; nenhuma interação com host ou operação de instalação/rollback executada.

---

**Fim do registro 056.**

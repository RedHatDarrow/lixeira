# Registro de andamento 069 — CI aprovada do handoff de gerações identity mutation

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit validado:** `527804ce859d0727229b0e52874acd36df0944f1`  
**Workflow:** `50990943808` — success

## 1. Matriz CI

Os jobs de matriz terminaram com sucesso:
- Python 3.12: PASS.
- Python 3.14: PASS.
- `compileall`: PASS.
- Sintaxe Bash: PASS.
- Suíte completa sob umask restritivo: PASS nos dois ambientes.

A suíte específica `tests/test_identity_mutation_transaction.py` contém 53 testes nesta revisão, incluindo os seis cenários de handoff/rotação adicionados em stats/068. A execução foi realizada pelo workflow do commit validado, com o módulo real `setup_core/identity_mutation.py`, não com o substituto local usado durante o desenvolvimento.

## 2. Escopo aprovado

A CI valida:
- avanço do journal para `identity-mutation-v3` / schema 3;
- persistência de `generation_id` e geração anterior incorporada ao journal preparado;
- recuperação da geração anterior após rollback/crash antes do novo COMMITTED;
- cleanup identity-safe e idempotente dos backups UPDATE/REMOVE após o novo COMMITTED;
- preservação de backup substituído por novo inode, mesmo com bytes iguais;
- retry da limpeza via `recover()`;
- dry-run somente leitura com geração ativa COMMITTED;
- nova semântica de `apply()` para iniciar a próxima geração.

A aprovação não representa integração da fase 08 nem validação no CachyOS. Não houve execução de `sync --install`, `sync --rollback`, daemon-reload ou alteração de drop-ins, catálogo ou configuração do host.

## 3. Continuidade

1. Integrar a fase 08 ao transactor, preservando o CLI e a geração de regras TOML.
2. Reconhecer o manifesto/transação legado estritamente: leitura pode reportar estado legado; rollback legado sem identidade é recusado; estado legado só admite no-op após validação exata, sem adoção/conversão automática.
3. Expandir `tests/test_phase08.py` para cobrir a integração CREATE/KEEP/UPDATE/REMOVE, migração exata do Kando, conflitos externos e recuperação.
4. Aprovar CI em Python 3.12/3.14 antes de preparar um coletor host somente leitura (`sync --status` e `sync --dry-run`).
5. Não executar install ou rollback real como teste.

**Estado:** journal v3 e handoff de gerações aprovados na CI; 53 testes específicos na suíte; integração à fase 08 e validação host continuam pendentes.

---

**Fim do registro 069.**

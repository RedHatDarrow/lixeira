# Registro de andamento 065 — CI aprovada das primitivas identity mutation

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit validado:** `f41ea9b4ce4d09676e6ba551fdf056a4f5d05e4f`  
**Workflow:** `50975055713` — sucesso

## 1. Matriz CI

Os jobs passaram:
- Python 3.12 (`157369440686`): **246 testes — OK**.
- Python 3.14 (`157369441285`): **246 testes — OK**.
- `compileall`: PASS nos dois ambientes.
- Sintaxe Bash do stub de fase 07: PASS.
- Verificação condicional do `NEXT.sh`: PASS, arquivo ausente como esperado.

A execução inicial `50974173750` falhou apenas no fixture que pressupôs modo 0644 sob umask 077; correção em stats/063. A execução seguinte `50974647916` apontou que o commit intermediário havia omitido o módulo na árvore Git; causa e restauração documentadas em stats/064. A CI atual importa o módulo e executa toda a suíte.

## 2. Cobertura aprovada

Os 14 testes em `tests/test_identity_mutation.py` passaram, incluindo captura de identidade, detecção de novo inode com conteúdo igual, rejeição de symlink/hardlink, validação de ancestrais, stage/fsync, promoção hard link no-replace, exchange e rename no-replace.

A aprovação valida somente as primitivas. Não existe ainda `IdentityMutationTransaction`; journal, apply, recuperação, rollback, activation_pending e integração à fase 08 continuam pendentes. Nenhuma configuração de host, catálogo TOML, drop-in ou unidade systemd foi alterada.

**Estado:** primitivas fd-relative aprovadas na matriz Python 3.12/3.14; classe transacional completa não implementada; sem necessidade de ação no host.

---

**Fim do registro 065.**

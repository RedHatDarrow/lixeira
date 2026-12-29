# 040 — CI aprovada do diagnóstico dos scopes bloqueadores

**Data:** 29/12/2026  
**Commit validado:** `f9b86d60d4c5de35f1724edb352f46b6a09d85f1`  
**CI:** [#284 — Validate setup project](https://github.com/RedHatDarrow/lixeira/actions/runs/52615184592)

## Resultado

A CI concluiu com sucesso nos dois jobs:
- Python 3.12: **558 testes aprovados**.
- Python 3.14: **558 testes aprovados**.
- `compileall`: PASS.
- sintaxe dos scripts Bash mantidos: PASS.
- validação sintática do `NEXT.sh`, quando presente: PASS (o handoff foi removido durante a etapa de CI, logo o job confirmou corretamente sua ausência intencional).

As mensagens de erro exibidas em alguns testes de CLI são fixtures que validam rejeição de argumentos inválidos; a suíte terminou com `Ran 558 tests` e `OK` em ambos os jobs.

## Estado do handoff

O `NEXT.sh` permanece ausente nesta etapa intermediária. A prova 002 corrigida ainda precisa ser executada no host. O próximo commit será isolado e recolocará somente `NEXT.sh`, chamando o script de manutenção como usuário normal, sem `sudo`.

A execução mostrará no terminal local os scopes ativos que bloqueiam a prova, com Slice e preferência OOM; essas identidades não serão persistidas no relatório. Fechar o aplicativo correspondente pelo fluxo normal e repetir a prova, se necessário. Não encerrar processos via script, não alterar propriedades e não remover o drop-in OOMD legítimo da fase 06.

A regra genérica de produção `app-.scope` permanece inativa. Somente um relatório host 028 integralmente PASS, incluindo os cenários genérico, override interativo, controle negativo, preservação dos scopes/OOMD e limpeza, permite implementá-la.

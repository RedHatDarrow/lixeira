# 025 — CI e handoff da auditoria revisada de scopes

**Data:** 22/12/2026 (America/Sao_Paulo).  
**Código validado:** `effc2df3db9b697b732362b5151a6205e86af648`.  
**Workflow:** [Validate setup project — execução #127](https://github.com/RedHatDarrow/lixeira/actions/runs/51221687798).

## Resultado da CI

<badge color="success">CI aprovada</badge>

Os dois jobs foram concluídos com sucesso:

| Ambiente | Suíte completa | Compileall | Bash / entrypoint |
|---|---:|---|---|
| Python 3.12 | 378 testes — PASS | PASS | PASS |
| Python 3.14 | 378 testes — PASS | PASS | PASS |

Os logs confirmam `Ran 378 tests` e `OK` em Python 3.12 e Python 3.14. Também passaram a compilação de todas as fontes Python, a sintaxe do stub Bash da fase 07 e a validação do entrypoint. Antes deste handoff, `NEXT.sh` estava ausente.

## Handoff host publicado

O commit atual acrescenta `NEXT.sh` na raiz como último commit antes da execução. Ele recusa root e executa exclusivamente o coletor:

```bash
./NEXT.sh
```

Executar como usuário normal, na sessão gráfica habitual, sem `sudo`. Não iniciar aplicativos, transferências ou carga artificial para produzir observações. O relatório sanitizado será criado em `setup/log/info/013_auditar_scopes_transitorios_<timestamp>.txt`.

## Escopo preservado

- `data/app-policy.toml` não foi alterado.
- Nenhum drop-in, slice, propriedade runtime ou unidade foi alterado.
- O coletor não inicia/para unidades, não recarrega systemd e não usa Polkit/sudo.
- A fotografia antiga continua sem distinguir a variante Chromium; a nova coleta ainda está pendente.
- KIO permanece não confirmado: o coletor observa apenas unidades systemd allowlisted e não varre processos.
- Nenhuma regra deve ser adicionada por inferência; revisar o novo relatório antes de qualquer mudança de política.

**Estado:** aguardando a execução do `NEXT.sh` e o retorno do relatório. Não criar commits adicionais até a revisão dessa coleta.

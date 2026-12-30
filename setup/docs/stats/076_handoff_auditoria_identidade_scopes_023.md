# 076 — Handoff final da auditoria read-only de identidade dos scopes

**Data:** 30/12/2026. **Branch:** main. **Commit de preparação:** f32bf92202df719174aea13e3903d5bd033bb442.  
**CI de preparação:** execução 52791723162 — Python 3.12 e 3.14, 589 testes por runtime, `compileall` e sintaxe Bash PASS.

## Handoff publicado

O NEXT.sh é publicado isoladamente como último commit antes da ação host. O script verifica:
- resolução do caminho do próprio script e do diretório canônico `setup/`;
- existência e destino correto do symlink `PROJETO`;
- execução como usuário normal e em terminal interativo;
- presença do coletor 023 como arquivo regular, não symlink.

Em seguida executa somente:

```bash
python3 -B setup/tools/info/023_auditar_scopes_process_cgroups_readonly.py
```

Não chama preflight ou install da fase 08, prova mutável 002, sudo/Polkit, rollback/recovery, daemon-reload, set-property, start/stop/restart ou qualquer controle de unidades/processos.

## Coleta esperada

Relatório sanitizado: `setup/log/info/027_auditar_scopes_process_cgroups_<timestamp>.txt`.

O coletor investiga scopes `generic_scope` e scopes sem família reconhecida, correlacionando ControlGroup e processos/cgroups do usuário. Registra somente ordinais, estados e buckets fixos. A assinatura minimizada do daemon AppManager identifica modo de inicialização, não atualização ativa.

## Instrução ao usuário

Após sincronizar o commit final na branch `main`, execute `./NEXT.sh` como usuário normal em terminal interativo. Envie o relatório 027 pelo fluxo normal do repositório. Não copie saídas brutas do terminal, não repita a instalação e não altere o catálogo manualmente.

**Estado após publicação:** aguardar relatório 027; nenhum commit adicional até sua análise.

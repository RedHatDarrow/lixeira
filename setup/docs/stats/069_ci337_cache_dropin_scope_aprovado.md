# CI #337 aprovada — registro do cache de drop-ins app-scope

**Data:** 30/12/2026. **Branch:** `main`. **Commit:** `17ce204d8b28ae519bb42f360266132d5de28717`. **Workflow:** [#337 — Validate setup project](https://github.com/RedHatDarrow/lixeira/actions/runs/52700631439).

## Validação automatizada

A execução concluiu com sucesso:
- Python 3.12: **586 testes aprovados**.
- Python 3.14: **586 testes aprovados**.
- `compileall`: PASS.
- Sintaxe dos scripts Bash: PASS.
- Verificação de sintaxe do `NEXT.sh`, quando presente: PASS.
- Ausência de `NEXT.sh` durante a etapa de preparação: PASS.

Os testes novos cobrem:
- registro pelo manager com `systemctl --user set-property --runtime`, reaplicando a preferência OOM efetiva;
- criação e limpeza do seed `50-ManagedOOMPreference.conf` e do guard exato;
- destino `$XDG_RUNTIME_DIR/systemd/user.control` para unidades não transient e `$XDG_RUNTIME_DIR/systemd/transient` para unidades transient;
- preservação de Slice/OOM;
- recusa de diretório não registrado com conteúdo desconhecido;
- dispensa do seed quando o diretório já aparece em `DropInPaths`;
- preservação do fragmento transient e limpeza dos diretórios por device/inode.

## Limites

A CI confirma testes automatizados e sintaxe; não executa o user manager systemd do host. A próxima prova 028 deve confirmar que o manager reconhece o guard específico depois de registrar a pasta pelo próprio writer. Mesmo com PASS da CI, a regra genérica `app-.scope` permanece inativa até que os cenários genérico, override, controle negativo, preservação dos scopes existentes/OOMD e cleanup sejam todos PASS no relatório host.

Nenhum `app-policy.toml`, phase08, drop-in OOMD, unidade ou configuração host foi alterado. `NEXT.sh` permanece ausente nesta sincronização documental; o próximo commit será exclusivamente o handoff final.

# Correção do parsing shell-quoted de DropInPaths

**Data:** 30/12/2026. **Branch:** \`main\`. **Relatório host:** \`028_validar_dropin_generico_app_scope_20261230T073513_876889Z.txt\`. **Base:** \`ea70b15f794eec32e25c90b405dd3a023cd6e844\`.

## Resultado host

A execução detectou systemd CLI 263 e passou no preflight. A captura dos scopes ativos também passou, mas o registro dos guards falhou com \`SCOPE_GUARD_REGISTRATION_NOT_LOADED\`. Os testes genérico, override e controle negativo ficaram \`NOT_RUN\`. A limpeza passou: scopes próprios \`NOT_REQUIRED\`, remoção dos drop-ins/diretórios PASS, segundo \`daemon-reload\` PASS e preservação dos scopes/OOMD após cleanup PASS. O relatório confirma que catálogo e política persistente não foram escritos.

## Diagnóstico e correção

O writer \`systemctl --user set-property --runtime\` cria o seed e registra a pasta específica no manager. A verificação subsequente lê \`DropInPaths\` via \`systemctl show\`. Essa propriedade é um array D-Bus de strings; a saída humana do systemctl aplica \`shell_maybe_quote\` a cada elemento. O parser antigo fazia apenas \`.split()\`, que não remove quoting nem recompõe barras invertidas em caminhos de unidades com nome escapado. Assim, a igualdade textual do caminho do seed podia falhar apesar da criação do arquivo.

A ferramenta agora usa \`shlex.split(..., comments=False, posix=True)\` para reconstruir a lista. A igualdade continua sendo pelo caminho completo; verificações de identidade device/inode, conteúdo, propriedades efetivas e limpeza permanecem intactas. Quoting malformado é erro fail-closed \`DROPIN_PATHS_PARSE_FAILED\`; não existe fallback por nome de arquivo.

A regressão inclui um caminho com \`\x2d\` no formato shell-quoted emitido pelo systemctl e valida rejeição de aspas incompletas. A fixture transient também reproduz esse formato.

## Limites e próximo gate

Esta etapa não altera \`data/app-policy.toml\`, a fase 08, o drop-in OOMD legítimo da fase 06, nem qualquer configuração do host. Não ativa a regra genérica \`app-.scope\`. CI completa em Python 3.12/3.14, compileall, verificações Bash e uma nova execução host 028 integralmente PASS continuam obrigatórios.

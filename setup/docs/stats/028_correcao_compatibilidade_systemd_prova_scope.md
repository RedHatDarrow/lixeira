# Correção da compatibilidade de versão na prova app-.scope

**Data:** 29/12/2026  
**Relatório analisado:** `log/info/028_validar_dropin_generico_app_scope_20261229T121949_959662Z.txt`  
**Base:** `main`, após o handoff `efae7afc4befa462d14b88a5d72604b81e06e76f`.

## Diagnóstico

A terceira tentativa da prova foi bloqueada no preflight com `SYSTEMD_VERSION_MISMATCH`. Todos os cenários permaneceram `NOT_RUN`; a limpeza ficou `NOT_REQUIRED`. Nenhum drop-in, scope ou diretório temporário foi criado, nenhum `daemon-reload` ocorreu e nenhuma política persistente foi alterada.

A causa foi a comparação rígida `systemd_major == 262`. O valor 262 veio de uma fotografia anterior do host, não de uma exigência funcional da prova. A verificação necessária cobre a busca de drop-ins por truncamento progressivo do nome da unidade e as propriedades de resource control usadas pelos scopes.

## Compatibilidade técnica

A documentação upstream de `systemd.unit` já descreve os diretórios de drop-in por prefixo no systemd 247, inclusive diretórios formados pelo truncamento do nome após hífens: https://www.freedesktop.org/software/systemd/man/247/systemd.unit.html. A documentação de `systemd.resource-control` documenta as opções aplicáveis a scopes e `ManagedOOMPreference` no systemd 248: https://www.freedesktop.org/software/systemd/man/248/systemd.resource-control.html.

Portanto, o preflight passa a aceitar **systemd CLI >=248**, não apenas 262. A versão lida por `systemctl --version` identifica a versão do cliente/toolchain instalado; não é apresentada como leitura direta da versão do daemon ativo. A compatibilidade funcional real continua a ser verificada nas propriedades do user manager conectado.

## Alterações

- Substitui a exigência de igualdade com 262 por um mínimo documentado de 248.
- Diferencia `SYSTEMD_CLI_VERSION_UNDETECTED` e `SYSTEMD_CLI_VERSION_UNSUPPORTED`.
- Registra no relatório somente a major do cliente CLI (ou `UNKNOWN`), sem gravar a saída bruta de `systemctl --version`.
- Exibe a major CLI detectada e o mínimo no terminal.
- Acrescenta testes para rejeitar 247/versão desconhecida e aceitar 248 e versões posteriores.
- Atualiza SPEC e documentação de manutenção para refletir o contrato revisado.

## Salvaguardas preservadas

A prova continua exigindo usuário normal, TTY de entrada e saída, user manager conectado, comandos necessários e slices de destino carregadas. Captura scopes app-* existentes antes do reload, bloqueia quando não consegue garantir preservação, usa unidades aleatórias, cria apenas drop-ins temporários, inicia apenas os três scopes próprios e remove os artefatos por identidade device/inode. Não toca em `data/app-policy.toml`, políticas persistentes, aplicativos reais ou regras de produção.

## Estado

- Diagnóstico do bloqueio concluído.
- Código, testes e documentação preparados para CI automatizada.
- **Prova real do host ainda pendente**; nenhum PASS funcional foi obtido.
- Após CI aprovada, publicar um novo `NEXT.sh` isolado. Só um relatório 028 com todos os gates e a limpeza em PASS autoriza implementar a regra genérica `app-.scope`.

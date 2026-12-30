# 062 — Guard na árvore transient para scopes transitórios

**Data:** 30/12/2026 (America/Sao_Paulo)  
**Relatório host:** `log/info/028_validar_dropin_generico_app_scope_20261230T052323_084786Z.txt`.  
**Base:** `main`, commit `3e1b7fb331272699c09fbc4fa37972110f10d8a3`.

## Evidência

A coleta encontrou quatro scopes app-* que exigiam guard. Os quatro arquivos foram criados e permaneceram com a identidade device/inode esperada; três caminhos apareceram em `DropInPaths`, mas um não. Todas as consultas systemd passaram e as propriedades efetivas (identidade, estado, Slice e ManagedOOMPreference) permaneceram iguais. A limpeza terminou em PASS.

O único guard ausente correspondia simultaneamente a uma unidade com nome escapado (`\x2d`) e a um scope transitório: `FragmentPath` estava na árvore transient do usuário, `UnitFileState=transient`, `NeedDaemonReload=no` e havia um único nome, sem aliases. Como essas características ocorreram no mesmo candidato, o relatório não permite atribuir a falha exclusivamente ao escape do nome ou ao tipo transitório.

## Diagnóstico técnico e ajuste

O systemd 263 lista `$XDG_RUNTIME_DIR/systemd/transient` no caminho de busca do user manager e inclui os diretórios de drop-in no carregamento de unidades. Seu código também redireciona drop-ins escritos por operações como `systemctl set-property` para o diretório transient quando a unidade é transitória:
- Manual `systemd.unit(5)`, caminhos do user manager: https://www.freedesktop.org/software/systemd/man/263/systemd.unit.html
- Código `unit_drop_in_dir()` do systemd 263: https://github.com/systemd/systemd/blob/v263/src/core/unit.c

A revisão altera a prova 002:
- Se `UnitFileState=transient` ou o `FragmentPath` apontar para a árvore transient, o guard é criado como `<unit>.scope.d` ao lado do fragmento transient.
- O `FragmentPath` deve ser um filho direto esperado de `$XDG_RUNTIME_DIR/systemd/transient`; a cadeia runtime é verificada com `lstat`, sem symlinks, owner divergente ou permissões graváveis por grupo/outros.
- Unidades não transitórias continuam usando `~/.config/systemd/user/<unit>.scope.d`.
- A verificação consulta o caminho realmente criado, exige correspondência exata em `DropInPaths` e confirma a identidade do arquivo.
- A limpeza remove somente o arquivo de guard e diretório criado pela execução, nunca o fragmento transient da unidade.

Foram adicionados testes para criação no diretório transient, verificação do caminho reportado, preservação do fragmento e recusa de `FragmentPath` fora da árvore runtime esperada.

## Salvaguardas e próximo passo

A prova continua fail-closed: todo guard precisa aparecer exatamente em `DropInPaths`; o ajuste de destino não relaxa o gate. Nenhuma unidade/app real é encerrada ou movida, e não há alteração na política de produção, TOML, fase 08 ou OOMD da fase 06.

O `NEXT.sh` foi removido durante a preparação. Próximos passos: CI nos runtimes suportados; depois, publicar um handoff isolado para repetir a prova host. Só um relatório 028 integralmente PASS autoriza implementar `app-.scope` genérico em produção.

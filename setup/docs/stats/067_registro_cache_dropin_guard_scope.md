# Registro no cache de caminhos do systemd para guards app-scope

**Data:** 30/12/2026. **Branch:** `main`. **Relatório host:** `028_validar_dropin_generico_app_scope_20261230T063647_396812Z.txt`. **Base:** `395423d147fc350f37b5ee017b1b40dd4c493575`.

## Evidência

A quarta prova após a introdução do controle de nome escapado terminou em FAIL. O scope de controle permaneceu ativo; o drop-in genérico `app-.scope.d` apareceu em `DropInPaths`; o guard específico não apareceu. Slice/OOM permaneceram intactos e a limpeza passou. As demais verificações funcionais não foram iniciadas porque o gate de guards falhou.

## Diagnóstico técnico

A inspeção do código systemd v263 mostra:
- `unit_file_expand_dropin_names()` gera o nome exato e os prefixos truncados: https://github.com/systemd/systemd/blob/v263/src/shared/dropin.c#L157-L239
- `unit_file_add_dir_if_exists()` filtra diretórios pelo `unit_path_cache`: https://github.com/systemd/systemd/blob/v263/src/shared/dropin.c#L267-L307
- `unit_write_setting()` registra a pasta criada no cache do manager: https://github.com/systemd/systemd/blob/v263/src/core/unit.c#L4908-L4984
- `unit_drop_in_dir()` encaminha unidades transitórias para o diretório transient: https://github.com/systemd/systemd/blob/v263/src/core/unit.c#L4756-L4769
- O setter de `ManagedOOMPreference` grava via `unit_write_settingf()`: https://github.com/systemd/systemd/blob/v263/src/core/dbus-cgroup.c#L1809-L1825
- A busca de user units contém os destinos runtime-control e transient: https://github.com/systemd/systemd/blob/v263/src/libsystemd/sd-path/path-lookup.c#L327-L334 e https://github.com/systemd/systemd/blob/v263/src/libsystemd/sd-path/path-lookup.c#L463-L490

Hipótese: a prova criou manualmente `<unit>.d` e o guard, sem registrar a pasta no cache em memória do user manager. A pasta genérica preexistente já estava no cache, por isso o drop-in `app-.scope.d` carregou enquanto o guard exato não. A hipótese é coerente com o código upstream, mas só será confirmada pela próxima reprodução no manager host.

## Correção preparada

Antes de criar o guard exato, a prova:
1. verifica se a pasta específica já aparece em `DropInPaths`;
2. quando necessário, exige que a pasta esteja ausente ou vazia e que o seed não exista;
3. chama `systemctl --user set-property --runtime UNIT ManagedOOMPreference=<valor atual>`, reaplicando exatamente o valor capturado;
4. confirma que o manager criou `50-ManagedOOMPreference.conf`, que a pasta passou a aparecer em `DropInPaths` e que Id/ActiveState/Slice/OOM continuam iguais;
5. cria o guard de alta precedência ao lado do seed, fixando Slice e ManagedOOMPreference;
6. rastreia seed, guard e diretórios criados por device/inode; a limpeza é seguida de daemon-reload mesmo se a gravação do seed falhar após a criação da pasta, para reconstruir o cache.

Unidades transitórias usam `$XDG_RUNTIME_DIR/systemd/transient`; unidades não transitórias usam `$XDG_RUNTIME_DIR/systemd/user.control`. Não usar `set-property` para `Slice` em unidade ativa: systemd recusa mudança de Slice quando a unidade já está ativa. O valor OOM reaplicado não muda a política efetiva. Se a pasta já estiver registrada, não é criado seed.

## Estado

O patch foi preparado nos arquivos de manutenção/teste e documentação. Nenhum TOML, fase 08, drop-in OOMD, unidade, aplicação ou estado do host foi alterado. O `NEXT.sh` será removido durante esta preparação; a CI precisa aprovar Python 3.12/3.14, compileall e sintaxe Bash. Só então haverá novo handoff isolado. O próximo relatório 028 continua sendo o único critério para decidir a implementação produtiva.

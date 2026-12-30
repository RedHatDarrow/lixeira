# Prova isolada para nome escapado em app-.scope

**Data:** 30/12/2026. **Branch:** `main`. **Relatório analisado:** `028_validar_dropin_generico_app_scope_20261230T060652_055230Z.txt`.

## Evidência host

A segunda execução após a mudança de destino dos guards permaneceu em FAIL. O preflight, snapshot e proteção dos quatro scopes existentes passaram; os quatro arquivos de guard mantiveram a identidade device/inode correta. Todos os quatro foram criados na árvore transient, mas somente três caminhos exatos apareceram em `DropInPaths`. O candidato ausente continuou correlacionado com um nome de unidade contendo `\x2d`, `UnitFileState=transient`, `FragmentPath` na árvore runtime, `NeedDaemonReload=no`, um único nome e nenhum alias.

A limpeza, o segundo daemon-reload, a preservação dos scopes existentes após cleanup e a preservação do drop-in OOMD legítimo da fase 06 passaram. Como o gate de guards falhou, nenhuma das provas genérica, override ou controle negativo foi iniciada. Nenhuma política persistente foi escrita.

## Interpretação

A hipótese anterior de que bastava direcionar o guard para junto do fragmento transient está refutada como explicação suficiente: o relatório anterior falhava com os guards na configuração do usuário; este falha mesmo com todos os guards criados na árvore transient. A associação com o único nome escapado permanece forte, mas ainda não prova que `\x2d` isoladamente cause a falha.

A inspeção do código systemd v263 mostra que:
- `unit_drop_in_dir()` direciona gravações de propriedades de unidades transitórias para o diretório transient: https://github.com/systemd/systemd/blob/v263/src/core/unit.c#L4756-L4769
- `unit_find_dropin_paths()` usa o `search_path`, o ID e os aliases exatos da unidade: https://github.com/systemd/systemd/blob/v263/src/core/load-dropin.c#L19-L28
- A expansão das pastas de drop-in considera primeiro o nome exato e depois as variantes de prefixo: https://github.com/systemd/systemd/blob/v263/src/shared/dropin.c#L157-L245

Essas referências indicam que o destino transitório e a pasta com o nome exato são coerentes com o código upstream. Elas não explicam a ausência observada para uma unidade específica, que exige reprodução controlada no manager real.

## Próxima prova

A ferramenta 002 passa a criar um quarto scope temporário com ID contendo a sequência literal escapada `\x2d`, iniciado com `Slice=app.slice` e `ManagedOOMPreference=avoid`, antes do drop-in genérico. Para esse scope, cria um guard de unidade exata na árvore transient. Após instalar temporariamente o drop-in `app-.scope.d` e executar `daemon-reload`, verifica:
- o scope continua ativo;
- o caminho exato do drop-in genérico e do guard específico aparecem em `DropInPaths`;
- o arquivo de guard conserva a identidade criada;
- Slice continua `app.slice` e ManagedOOMPreference continua `avoid`.

O controle usa apenas um processo `sleep` próprio e um nome aleatório; não altera nem encerra aplicativos existentes. O cleanup para o scope de teste e remove os arquivos/diretórios somente pelas identidades device/inode, preservando seu fragmento transient. O relatório registra apenas estados fixos; nenhum nome de unidade, PID, caminho ou saída bruta é armazenado.

## Limites

O teste não ativa política persistente, não modifica `app-policy.toml`, fase 08 ou o drop-in OOMD da fase 06. Mesmo que o controle escapado passe, o relatório completo 028 ainda precisa retornar PASS em todos os guards existentes, generic, override, controle negativo e cleanup antes de qualquer implementação de produção. CI pendente nesta preparação.

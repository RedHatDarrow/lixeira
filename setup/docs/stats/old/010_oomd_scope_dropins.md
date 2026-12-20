# 010 — OOMD: integração dos scopes transitórios

Data: 2026-12-09

## Descoberta confirmada

O experimento no CachyOS/systemd 262 confirmou que um drop-in genérico em:

`~/.config/systemd/user/app-.scope.d/10-scope-prefix-probe.conf`

com:

```ini
[Scope]
ManagedOOMSwap=auto
ManagedOOMMemoryPressure=auto
```

é aplicado a um scope transitório Ghostty criado pelo fluxo Rofi:

`app-ghostty-surface-transient-665360.scope`

Propriedades observadas:

- `DropInPaths` aponta para `app-.scope.d/10-scope-prefix-probe.conf`.
- `ManagedOOMSwap=auto`.
- `ManagedOOMMemoryPressure=auto`.
- O scope não apareceu na lista de monitores individuais do `oomctl`.

O Ghostty iniciado pelo Hyprland usa outro mecanismo/unidade, por exemplo:

`app-Hyprland-ghostty@b54cdedc36ca5064.service`

Esse resultado não foi uma falha do teste de scope; era um serviço, não um scope.

## Alterações na fase 06

`06_oomd_tuning.sh` foi ampliado para gerenciar três drop-ins como uma transação:

1. `~/.config/systemd/user/slice.d/20-desktop-oomd-baseline.conf`
   - `ManagedOOMSwap=auto`
   - `ManagedOOMMemoryPressure=auto`
2. `~/.config/systemd/user/app.slice.d/30-desktop-oomd-monitor.conf`
   - `ManagedOOMSwap=auto`
   - `ManagedOOMMemoryPressure=kill`
   - limite `60%`, duração `10s`
3. `~/.config/systemd/user/app-.scope.d/10-desktop-oomd-defaults.conf`
   - `ManagedOOMSwap=auto`
   - `ManagedOOMMemoryPressure=auto`

O manifesto foi atualizado para FORMAT=3, incluindo `SCOPE_ACTION` e `SCOPE_SHA256`. Status, dry-run, instalação, migração de manifestos FORMAT=1/2 e rollback foram ajustados.

A verificação pós-instalação confere as propriedades efetivas dos `app-*.scope` carregados sob o gerenciador do usuário e exige que o `oomctl` mostre apenas `app.slice` como monitor de pressão nessa árvore e nenhum monitor de swap nela.

## Validações feitas

- `bash -n`: aprovado.
- Instalação simulada com topologia esperada: aprovado.
- Status e rollback de FORMAT=3: aprovados.
- Recusa e rollback ao encontrar scope ativo ainda configurado com `kill`: aprovados.
- Migração simulada de manifesto FORMAT=2: aprovada.
- Migração simulada de manifesto FORMAT=1 com app.slice em 30s para 10s: aprovada.

Esses testes foram realizados com comandos systemd/oomctl simulados em diretórios temporários. Não representam instalação no computador do usuário.

## Estado real no CachyOS

A fase 06 continua NÃO instalada. As tentativas anteriores foram revertidas com sucesso.

Antes de testar a nova versão, remover o arquivo experimental `app-.scope.d/10-scope-prefix-probe.conf` de forma verificada. Fechar a superfície Ghostty usada no experimento antes de remover o probe, para que a próxima unidade seja criada já sob a política definitiva.

Depois:

1. Remover o probe e executar `systemctl --user --no-pager daemon-reload`.
2. Executar `bash 06_oomd_tuning.sh --dry-run`.
3. Executar `bash 06_oomd_tuning.sh --install`.
4. Se um scope `app-*.scope` ainda estiver `kill`, o script fará rollback; fechar esse aplicativo/superfície e repetir a instalação sem relançá-lo até o sucesso.
5. Confirmar no manifesto FORMAT=3 e no `oomctl` que `app.slice` é o único monitor de pressão do UID e não há monitorização de swap nessa árvore.

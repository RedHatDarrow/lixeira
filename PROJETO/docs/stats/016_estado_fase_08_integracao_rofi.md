# 016 — Estado atual do projeto: fase 08 e integração do Rofi

**Data:** 12/12/2026  
**Estado:** fase 08 em preparação; não executar `sync --install` até concluir os mapeamentos e revisar o `sync --dry-run`.

Este registro consolida o ponto atual do projeto Omarchy → CachyOS/Hyprland. Ele deve ser lido junto dos registros anteriores, respeitando as decisões mais recentes deste documento e do `015_kando_e_classificacao_slices_apps.md` quando houver divergências históricas.

## 1. Base de memória já instalada

As fases 02 e 07 foram instaladas e verificadas no sistema. A fase 06 (systemd-oomd) foi preservada, sem alteração.

| Unidade | `MemoryLow` | Estado |
|---|---:|---|
| `user.slice` | 4 GiB | instalado e verificado |
| `user-1000.slice` | 4 GiB | instalado e verificado |
| `user@1000.service` | 4 GiB | instalado e verificado |
| `session.slice` | 1 GiB | instalado e verificado |
| `session-graphical.slice` | 1 GiB | instalado e verificado |
| `app.slice` | 2 GiB | instalado e verificado |
| `app-graphical.slice` | 1 GiB | instalado e verificado |
| `app-interactive.slice` | 1 GiB | instalado e verificado |

`session-graphical.slice` é filha de `session.slice`; os valores não são somados. `app-graphical.slice` e `app-interactive.slice` são filhas de `app.slice`, cujo orçamento é 2 GiB.

A montagem cgroup v2 confirmou `memory_recursiveprot enabled`. A fase 06 continua com o monitoramento OOMD em `app.slice` (pressão de memória `kill`, limite 60%, duração 10 s; sem monitor de swap), conforme verificado pelo script 07.

`IOWeight=300` está configurado em `app-interactive.slice`, mas sua eficácia proporcional no NVMe ainda não foi demonstrada. O estudo e eventual ativação de IOCost/BFQ no NVMe estão adiados e fora do escopo desta etapa.

## 2. Classificação vigente dos aplicativos

A distinção funcional atual é:

- `session.slice`: infraestrutura essencial da sessão.
- `session-graphical.slice`: shell e componentes gráficos essenciais, como Noctalia e Quickshell.
- `app.slice`: ancestral e fronteira de monitoramento OOMD dos aplicativos.
- `app-interactive.slice`: aplicativos prioritários para interação e responsividade; `CPUWeight=300`, `IOWeight=300` configurados e `ManagedOOMPreference=avoid` nas unidades individuais.
- `app-graphical.slice`: grupo padrão para aplicativos comuns que não recebem prioridade especial.

Classificação desejada nesta versão:

| Aplicativo | Grupo de destino | Observação |
|---|---|---|
| Kando | `interactive` | Decisão mais recente: prioritário; serviço e scope devem sair das slices atuais e ir para `app-interactive.slice`. |
| Rofi | `interactive` | Deve ser iniciado por `runapp` para obter unidade de aplicativo e receber a política do catálogo. |
| Dolphin | `interactive` | Template observado: `app-Hyprland-dolphin@.service`. |
| Ghostty | `interactive` | Template observado: `app-Hyprland-ghostty@.service`. |
| Kitty | `interactive` | Template observado: `app-Hyprland-kitty@.service`. |
| Noctalia | `session_graphical` | Template observado: `app-Hyprland-noctalia@.service`; unidade estava em `app-graphical.slice` na captura e precisa ser corrigida. |
| Quickshell | `session_graphical` | Template observado: `app-Hyprland-qs@.service`; unidade estava em `app-graphical.slice` na captura e precisa ser corrigida. |
| Firefox | `graphical` | Aplicativo comum; regra padrão `app-*.service` quando aplicável. |
| Vivaldi | `graphical` | Aplicativo comum; confirmar todas as unidades/scopes relevantes. |
| Qimgv | `graphical` | Aplicativo comum; template `app-qimgv@.service` já registrado no catálogo anterior. |

A classificação mais recente do Kando em `app-interactive.slice` substitui a classificação antiga em `app-graphical.slice` registrada em uma versão anterior do LOG/catálogo. Kando não pertence a `session-graphical.slice`: é um aplicativo prioritário, não infraestrutura essencial da sessão.

## 3. Situação específica do Rofi

A captura de processo identificou o Rofi (PID 383887) dentro do cgroup de `wayland-wm@hyprland.desktop.service`, portanto atualmente ele herda `session.slice` e não possui unidade própria de aplicativo nessa execução.

O fluxo de lançamento está sendo ajustado de forma localizada:

- `F.kill_or_run(command, runner)` aceita um executor opcional.
- Os dois bindings do Rofi já foram alterados para passar `tostring(P.run)` como executor, preservando o `pkill` e o comportamento de alternância abrir/fechar.
- Os comandos internos `-run-command 'runapp {cmd}'` do Rofi permanecem inalterados.
- Há um terceiro ponto de lançamento em `lua/programs_manager.lua` (`hl.dispatch(KR(P.rofi.drun))`) que ainda precisa receber o mesmo argumento `tostring(P.run)`.

Depois de atualizar também esse terceiro ponto, recarregar o Hyprland e abrir o Rofi por cada caminho, executar `python3 08_app_policy.py units` para descobrir o nome/template real da unidade criado pelo `runapp`. **Não presumir o nome da unidade antes de observá-lo.**

O Rofi deve ser adicionado ao `data/app-policy.toml` como grupo `interactive`, com o template efetivamente observado em `service_units` (ou `scope_units`, se a evidência real mostrar um scope). O drop-in não deve ser criado manualmente: o gerador da fase 08 deve produzi-lo e mantê-lo a partir do catálogo.

## 4. Pendências e divergências observadas

A listagem de unidades do gerenciador do usuário mostrou:

- Dolphin: `app-Hyprland-dolphin@...service`, atualmente em `app-graphical.slice` (duas instâncias observadas).
- Ghostty: `app-Hyprland-ghostty@...service`, atualmente em `app-graphical.slice`.
- Kitty: `app-Hyprland-kitty@...service`, atualmente em `app-graphical.slice`.
- Kando: `app-Hyprland-kando@...service` em `app-graphical.slice` e `app-menu.kando.Kando-1505.scope` em `session-graphical.slice`.
- Noctalia e Quickshell: unidades em `app-graphical.slice`, embora o destino funcional seja `session-graphical.slice`.
- Rofi: processo observado dentro do serviço do Hyprland; falta confirmar a unidade criada após o lançamento via `runapp`.

O catálogo anterior marcava Dolphin, Ghostty e Rofi como prioritários sem unidade mapeada. Dolphin e Ghostty já têm templates observados; Rofi depende do teste de lançamento via `runapp`.

## 5. Como a fase 08 deve aplicar as políticas

`08_app_policy.py` usa `data/app-policy.toml` como fonte da verdade e gera drop-ins systemd gerenciados. Para serviços `app-*.service`, há uma regra genérica para o grupo padrão (`graphical`) e regras específicas para grupos não padrão. Para scopes, o catálogo precisa registrar padrões explícitos; não presumir cobertura genérica de scopes.

A política gerada para unidades do grupo `interactive` deve incluir:

```ini
[Service]
Slice=app-interactive.slice
ManagedOOMPreference=avoid
```

Para unidades `scope`, a seção correspondente é `[Scope]`.

O gerador possui validação, manifesto, transação e rollback. Ele também reconhece e remove de forma transacional o drop-in legado conhecido do scope do Kando em `session-graphical.slice`, quando a sincronização do catálogo for instalada. A mudança efetiva de `Slice=` para unidades já carregadas exige que sejam encerradas/recriadas ou reiniciadas após a sincronização.

## 6. Próximos passos — ordem segura

1. Atualizar o terceiro lançamento do Rofi em `programs_manager.lua` para passar `tostring(P.run)`, mantendo os dois bindings já modificados.
2. Recarregar o Hyprland, abrir o Rofi pelos caminhos existentes e executar `python3 08_app_policy.py units`; registrar o template real criado por `runapp`.
3. Atualizar `data/app-policy.toml` para registrar os templates observados de Dolphin e Ghostty; adicionar o template real do Rofi; mover Kando para `interactive` e registrar serviço e scope; manter Kitty em `interactive`; manter Noctalia e Quickshell em `session_graphical`.
4. Executar:

   ```bash
   python3 08_app_policy.py validate
   python3 08_app_policy.py list
   python3 08_app_policy.py units
   python3 08_app_policy.py sync --dry-run
   ```

5. Revisar cada drop-in a criar/atualizar/remover, as regras genéricas e a limpeza do scope legado do Kando. Resolver qualquer pendência ou conflito antes da instalação.
6. Somente com o dry-run aprovado, executar `python3 08_app_policy.py sync --install`.
7. Encerrar/recriar os aplicativos afetados e verificar `Slice=`, `ControlGroup` e `ManagedOOMPreference` nas unidades reais. Confirmar que Rofi, Kando, Dolphin, Ghostty e Kitty estão em `app-interactive.slice`; Noctalia e Quickshell em `session-graphical.slice`; aplicativos comuns em `app-graphical.slice`.

**Não executar `setup.sh` para esta operação e não executar o script legado 12.** Não alterar as fases 02, 06 ou 07, que já estão instaladas e verificadas.

## 7. Fora do escopo atual

- Renomear `app-interactive.slice` / `app-graphical.slice` para nomes mais explícitos: proposta reservada para uma segunda versão, conforme LOG 014.
- Alterar o scheduler ou ativar IOCost/BFQ no NVMe: estudo adiado.
- Implementar as fases 09 e 10: permanecem pendentes após a conclusão e validação da fase 08.

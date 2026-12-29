# 021 — Avaliação da integração e validação dos launchers (etapa 10)

**Data:** 28/12/2026 (America/Sao_Paulo)  
**Base:** `693748731f28f47d83dbfb250253ec3270751f81`  
**Tipo:** revisão documental e cruzamento de evidências host já existentes; nenhuma execução ou alteração no host.

## Objetivo

Concluir a etapa 10 verificando se os launchers continuam usando seus mecanismos nativos e se os serviços/scopes criados por eles são classificados pela fonte central `data/app-policy.toml` e pelos drop-ins gerados na fase 08. A etapa não cria launcher alternativo, não intercepta processos e não duplica classificação em Lua ou no gerenciador de programas.

## Evidências consideradas

| Caminho | Evidência host disponível | Resultado em relação ao catálogo |
|---|---|---|
| Dolphin / KIO | Relatório 023: um Dolphin em 61/61 amostras e cinco workers externos em 305 observações. Dolphin foi observado no scope próprio e workers no serviço Dolphin; ambos em `app-interactive.slice`. | Os dois padrões já cadastrados cobrem os processos observados. A relação direta de PPID não apareceu (0/305) e não é inferida. Os contadores pai/filho podem se sobrepor. |
| Ghostty | Auditoria 013 inicial: cinco scopes transitórios no bucket APP/NONE. Após inclusão do prefixo e sincronização única, auditoria posterior confirmou um scope ativo explícito em `app-interactive.slice`/AVOID. | A divergência observada foi corrigida pelo catálogo. O serviço Hyprland permanece com template próprio; ausência dele em uma fotografia posterior não prova falha. |
| Kitty | Auditorias 013 observaram scopes e serviço Kitty alinhados a `app-interactive.slice`/AVOID, inclusive depois da sincronização. | `kitty-.scope` e o template de serviço já cobrem os caminhos observados. |
| Kando | Auditoria posterior observou scope ativo explícito e alinhado a `app-interactive.slice`/AVOID. | O padrão Electron permanece no catálogo. Não recriar override legado manual. |
| Vivaldi / Chromium | Scopes observados em `app-graphical.slice`/NONE; serviço Vivaldi também alinhado ao grupo padrão. | Vivaldi mantém regra de scope específica; serviços `app-*.service` permanecem cobertos pelo default `graphical`. |
| Firefox | Duas fotografias /proc independentes encontraram um processo cada, em `app-graphical.slice`, no bucket fixo `FIREFOX_SERVICE`. | O serviço está coberto pelo drop-in genérico `app-.service.d` de `default_group=graphical`. O relatório não distingue a variante e não consulta diretamente `ManagedOOMPreference`; não foi criada regra adicional. |
| Rofi | O TOML registra o template `app-Hyprland-rofi@.service` em `interactive` e documenta confirmação anterior por execução real via `runapp`. As fotografias 013 recentes tiveram contagem zero para Rofi. | O template específico e o drop-in de grupo interativo já fazem parte do catálogo sincronizado. Uma contagem zero em fotografias instantâneas apenas indica que a unidade transitória não estava carregada naquele momento; não demonstra erro de lançamento ou de classificação. |
| Noctalia / Quickshell | Componentes essenciais do shell, registrados em `session_graphical`. | Permanecem na árvore de sessão; não devem ser tratados como aplicativos lançados no grupo `app.slice`. |
| Qimgv | Serviço KIO transitório já registrado e coberto pelo grupo padrão. | Não há evidência de divergência que justifique regra adicional. |

A instalação da fase 09 e atualização Ghostty foram confirmadas no relatório 019: uma única chamada de instalação, journal COMMITTED e 14/14 drop-ins EXACT. A auditoria Firefox e os relatórios Ghostty/KIO citados permanecem imutáveis em `log/info/`.

## Decisão

Não há lacuna atual, demonstrada por evidência, que justifique modificar o catálogo, reinstalar drop-ins ou alterar o mecanismo de qualquer launcher. Permanecem inalterados:

- os atalhos Rofi SUPER+S e SUPER+SHIFT+S e seu caminho por `runapp`;
- os mecanismos nativos de lançamento de Kando, Dolphin, Ghostty, Kitty, Vivaldi, Chromium e Firefox;
- o classificador único TOML + systemd e a regra genérica para serviços `app-*.service`;
- as slices e preferências OOM já instaladas.

O comportamento de alternância abrir/fechar dos atalhos Rofi não foi reexecutado nem medido nesta revisão. Ele permaneceu intocado; portanto, este registro não afirma ter testado eventos de teclado ou a UX de alternância. A contagem zero de Rofi tampouco é usada como evidência de divergência. Uma validação dinâmica adicional só será necessária se surgir uma discrepância observável no host.

A intenção portátil `IOWeight=300` não foi avaliada nesta etapa. A limitação de balanceamento proporcional de I/O do hardware atual permanece restrita ao host atual; não foi tentada habilitação de controlador, scheduler, BFQ ou IOCost.

## Encerramento

A etapa 10 de integração/validação da classificação dos launchers está concluída por revisão das evidências existentes, sem mudança de código, catálogo ou host. Não foi necessária nova coleta; nenhum `NEXT.sh` deve ser publicado ou mantido. O estado fica registrado na SPEC 2.53 e neste incremental 021.

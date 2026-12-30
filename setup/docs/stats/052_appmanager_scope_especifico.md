# 052 — Regra específica para o daemon AppManager

**Data:** 29/12/2026 (America/Sao_Paulo)  
**Base:** main, commit `afb4a8cd060899795cf12d32490484d111301cf9`.  
**Relatório host:** `log/info/027_auditar_scopes_process_cgroups_20261230T020530_345769Z.txt`.  
**Tipo:** análise de evidência, registro no catálogo e extensão da auditoria; nenhuma alteração host executada neste commit.

## Evidência

A coleta foi concluída em PASS às 02:05:30 UTC (29/12/2026 23:05:30 em America/Sao_Paulo). Foram enumerados 9 scopes, com 4 candidatos desconhecidos, 4 consultas bem-sucedidas e 5 associações de processos sem falhas de leitura, identidade ou cgroup.

O candidato anônimo 02 foi o único com `appmanager_background_update_mode=YES`: uma associação, origem `APPIMAGE_MOUNT`, política efetiva `app.slice`/`ManagedOOMPreference=none`. O candidato 01 (Desktop Plus) recebeu NO, candidato 04 (`APP_MANAGER_FUSE_RUNTIME`) recebeu NO e TMUX recebeu NO/INVALID nas duas associações. A distribuição global do modo foi YES=1, NO=3, UNAVAILABLE=0, UNVERIFIED=0, INVALID=1. Todos os candidatos consultados tinham OOM NONE; os dois scopes com prefixo app-* continuavam fora de app-graphical.slice.

A assinatura YES identifica o daemon persistente em modo background, não prova que download ou instalação estivesse em curso. O resultado não autoriza reclassificar o runtime FUSE nem Desktop Plus.

## Derivação do scope específico

O código upstream do AppManager cria seu autostart em `com.github.AppManager.desktop` (em `$XDG_CONFIG_HOME/autostart`). O systemd documenta a convenção de unidades XDG `app-<AppID>-<RANDOM>.scope`. Aplicando o desktop ID `com.github.AppManager`, o padrão específico é:

`app-com.github.AppManager-.scope`

Referências:
- [AppManager: criação do autostart desktop](https://github.com/kem-a/AppManager/blob/727d2419c1b5960a67cec110bc73712173f6211f/src/core/background_update_service.vala#L52-L73)
- [systemd: convenção XDG de nomes de unidades para aplicativos](https://systemd.io/DESKTOP_ENVIRONMENTS/)
- [Desktop Entry Specification: identidade do arquivo .desktop](https://specifications.freedesktop.org/desktop-entry/latest-single/#desktop-file-id)

A regra foi incluída em `data/app-policy.toml` como aplicação `appmanager`, grupo `graphical`. O grupo padrão mantém `ManagedOOMPreference=none` e direciona o scope para `app-graphical.slice`.

## Limites de escopo

- Não ativa nem implementa `app-.scope.d` genérico.
- Não inclui `app-desktop\\x2dplus-*.scope` (Desktop Plus).
- Não inclui `uruntime-fuse-AppManager-*.scope`; o helper permanece fora desta regra.
- Não altera regras de TMUX nem os demais mapeamentos.
- Não encerra/reinicia processos existentes nem força mudança de cgroup de um scope já carregado.
- O auditor 012 reconhece a família AppManager e compara Slice/OOM efetivos com o catálogo, sem persistir IDs dinâmicos.

## Próximo passo host

O handoff seguinte executará `sync --dry-run`, seguido de `sync --install` somente se o preflight retornar sucesso, e depois o auditor read-only 012 (relatório 013). A fase 08 usa a transação identity-v3, recusa adotar objetos não gerenciados e valida propriedades efetivas; scopes já carregados podem permanecer na slice anterior até uma próxima inicialização. Não reiniciar AppManager automaticamente. A regra global `app-.scope` continua suspensa por `EXISTING_APP_SCOPE_WOULD_CHANGE`.

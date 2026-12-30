# 049 — Identificação sanitizada do daemon AppManager em segundo plano

**Data:** 29/12/2026 (America/Sao_Paulo)  
**Base:** main, commit 0e3ed1366f5184965129fd98c4b7dbe774127438.  
**Relatório host:** log/info/027_auditar_scopes_process_cgroups_20261230T013238_140369Z.txt.  
**Tipo:** análise de evidência host e ampliação read-only do coletor; nenhum estado do host foi alterado nesta etapa.

## Resultado da coleta

A fotografia foi coletada em 30/12/2026 às 01:32:38 UTC (29/12/2026 22:32:38 em America/Sao_Paulo) e terminou em PASS. Foram enumerados 9 scopes, com 4 candidatos desconhecidos consultados com sucesso. Não houve falhas de consulta, cgroup inválido/duplicado, processo fora da árvore do usuário ou mudança de identidade/cgroup durante a correlação. Cinco associações de processos foram obtidas.

| Candidato anônimo | Família/prefixo | Slice | OOM | Processos | Origem executável |
|---|---|---|---|---:|---|
| 01 | DESKTOP_PLUS / APP | OTHER | NONE | 1 | APPIMAGE_MOUNT=1 |
| 02 | APP_OTHER / APP | APP | NONE | 1 | APPIMAGE_MOUNT=1 |
| 03 | TMUX_SPAWN / TMUX | SESSION | NONE | 2 | OTHER=1, UNAVAILABLE=1 |
| 04 | APP_MANAGER_FUSE_RUNTIME / URUNTIME | APP | NONE | 1 | OTHER=1 |

A distribuição global foi APPIMAGE_MOUNT=2, OTHER=2, UNAVAILABLE=1; APPIMAGE_UPDATE_TOOL=0 e APPMANAGER_APPIMAGE_MOUNT=0. Os dois scopes com prefixo app-* permanecem fora de app-graphical.slice: um está em Slice OTHER e o outro em app.slice, ambos com ManagedOOMPreference=none.

A coleta confirma dois executáveis associados a mountpoints AppImage, mas não contém nome/basename que permita atribuí-los a programas específicos. A distribuição zero da allowlist externa AppImageUpdate/appimageupdatetool também não exclui uma rotina de atualização implementada pelo próprio aplicativo.

## Evidência upstream do AppManager

O repositório upstream kem-a/AppManager implementa um serviço próprio de atualização em segundo plano:

- O arquivo de autostart escreve Exec=<exec_path> --background-update, habilita o autostart e define atraso de 15 segundos.
- spawn_daemon() usa exatamente o vetor de dois argumentos {exec_path, "--background-update"}.
- O código descreve esse padrão como a assinatura de seu daemon e evita correspondências genéricas por substring.
- application.vala trata a opção localmente e chama run_daemon(), sem encaminhar a chamada à instância GUI.
- O daemon faz verificações quando o intervalo vence, após reconexão de rede ou retorno da suspensão. Se auto-update-apps estiver habilitado, chama update_all(); caso contrário, executa somente probe_updates() e notifica.

Fontes de código, fixadas no commit upstream 727d2419c1b5960a67cec110bc73712173f6211f:
- [Autostart e spawn do daemon](https://github.com/kem-a/AppManager/blob/727d2419c1b5960a67cec110bc73712173f6211f/src/core/background_update_service.vala#L52-L130)
- [Assinatura exata do processo](https://github.com/kem-a/AppManager/blob/727d2419c1b5960a67cec110bc73712173f6211f/src/core/background_update_service.vala#L144-L149)
- [Atualização automática versus modo apenas-notificação](https://github.com/kem-a/AppManager/blob/727d2419c1b5960a67cec110bc73712173f6211f/src/core/background_update_service.vala#L238-L309)
- [Entrada do modo daemon](https://github.com/kem-a/AppManager/blob/727d2419c1b5960a67cec110bc73712173f6211f/src/application.vala#L125-L135)

Assim, a hipótese é tecnicamente plausível e merece uma observação direta. Contudo, o relatório 027 atual não leu argumentos e não confirma se algum dos candidatos observados era o daemon.

## Extensão read-only planejada

O coletor 023 será ampliado para testar, em cada processo já associado por cgroup:

1. Abrir /proc/PID/cmdline em modo read-only, no-follow.
2. Descartar argv[0] byte a byte sem armazenar seu caminho.
3. Comparar apenas argv[1] ao token fixo --background-update.
4. Consultar somente um byte após o token para rejeitar argumentos extras; nunca ler ou reter outros argumentos.
5. Repetir a verificação e exigir o mesmo resultado para o PID/starttime e cgroup estáveis já validados.

O relatório persistirá somente o bucket appmanager_background_update_mode: YES, NO, UNAVAILABLE, UNVERIFIED ou INVALID, por candidato e em distribuição global. Linha de comando, argv[0], outros argumentos, nomes, caminhos e valores arbitrários não serão gravados. A coleta continua limitada a processos que já estejam associados a scopes candidatos.

**Interpretação do bucket YES:** confirma que a fotografia contém um processo com a assinatura exata de invocação do daemon AppManager. Não comprova que um download ou instalação estivesse em curso: o daemon pode aguardar o próximo intervalo ou estar em modo apenas-notificação. O bucket NO significa somente que a assinatura não correspondeu na fotografia.

## Limites e salvaguardas

- Nenhuma alteração no data/app-policy.toml, nos drop-ins, nas slices, em unidades ou em cgroups.
- Nenhum início/fim/movimentação de processos ou unidades, daemon-reload, sudo ou Polkit.
- A prova mutável 002_validar_dropin_app_scope.py permanece suspensa pelo bloqueio histórico EXISTING_APP_SCOPE_WOULD_CHANGE.
- O drop-in OOMD legítimo da fase 06 em app-.scope.d deve continuar intacto.
- CI da nova extensão ainda pendente; depois da validação, publicar um NEXT.sh isolado para executar somente o coletor 023 e aguardar novo relatório 027.

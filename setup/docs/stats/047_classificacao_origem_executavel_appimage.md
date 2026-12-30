# 047 — Classificação sanitizada da origem executável AppImage

**Data:** 29/12/2026 (America/Sao_Paulo)  
**Base:** `main`, `f45de06b7fc7873ad16f566af76d4dc92d4f2d5e`.  
**Evidência analisada:** `log/info/027_auditar_scopes_process_cgroups_20261229T235024_747348Z.txt`.  
**Prova relacionada:** `log/info/028_validar_dropin_generico_app_scope_20261229T224756_963208Z.txt`.

## Resultado da coleta anterior

A coleta de 23:50:24 UTC listou 9 scopes: 4 reconhecidos e 4 desconhecidos. Todas as quatro consultas de propriedades dos candidatos passaram; não houve falha de consulta, ControlGroup inválido, caminho duplicado, falha de leitura de /proc ou mudança de identidade/cgroup durante a fotografia. Os quatro candidatos tiveram processos associados (cinco associações no total) e todos tinham `ManagedOOMPreference=none`.

| Candidato anônimo | Família/prefixo | Slice | OOM | Processos |
|---|---|---|---|---:|
| 01 | DESKTOP_PLUS / APP | OTHER | NONE | 1 |
| 02 | APP_OTHER / APP | APP | NONE | 1 |
| 03 | TMUX_SPAWN / TMUX | SESSION | NONE | 2 |
| 04 | APP_MANAGER_FUSE_RUNTIME / URUNTIME | APP | NONE | 1 |

Os dois scopes com prefixo `app-*` permanecem fora de `app-graphical.slice`: Desktop Plus foi classificado em Slice OTHER; o candidato genérico, em `app.slice`. A associação por ControlGroup comprova somente a localização dos processos na fotografia, não a finalidade do processo ou a política que deveria receber.

A prova temporária 002 foi novamente bloqueada com `EXISTING_APP_SCOPE_WOULD_CHANGE`, antes de criar arquivos/diretórios temporários, iniciar scopes, executar `daemon-reload` ou alterar política. A regra genérica `app-.scope` continua inativa. O relatório 029 anterior mostrou um diretório genérico não vazio, mas não identificou seu conteúdo; a coleta 028 posterior ultrapassou o preflight desse diretório e bloqueou pelos scopes app-* ativos. Não atribuir a entrada do relatório 029 sem nova evidência.

## Mudança implementada no coletor 023

A coleta anterior já relacionava scopes desconhecidos a processos por componentes exatos do ControlGroup e identidade PID/starttime, mas não observava o executável. Isso deixava sem resposta a pergunta sobre o processo associado ao runtime AppManager/FUSE.

A nova revisão lê apenas o alvo do symlink `/proc/PID/exe` para cada processo já associado. O alvo é consultado duas vezes, intercalado com as verificações existentes de stat e cgroup. Somente é classificado como verificado quando as duas leituras do alvo coincidem e as verificações de identidade/cgroup permanecem estáveis. O coletor não abre o executável, não lê seu conteúdo e não consulta `comm`, cmdline, environ, PPID ou arquivos do usuário.

Cada alvo é reduzido imediatamente a uma categoria allowlisted:

- `APPIMAGE_UPDATE_TOOL`: basename exato `AppImageUpdate` ou `AppImageUpdateTool` (case-insensitive na comparação interna; a lista efetiva usa os nomes normalizados definidos no código).
- `APPMANAGER_APPIMAGE_MOUNT`: alvo sob um componente de mountpoint `.mount_*` cujo nome contém AppManager.
- `APPIMAGE_MOUNT`: alvo sob outro mountpoint `.mount_*`.
- `APPIMAGE_FILE`: basename terminado em `.AppImage`.
- `OTHER`: alvo absoluto válido que não corresponde aos padrões acima.
- `UNAVAILABLE`: o symlink não pôde ser lido.
- `UNVERIFIED`: as duas leituras retornaram alvos diferentes.
- `INVALID`: alvo fora do formato esperado ou inválido.

O relatório adiciona a contagem por categoria dentro de cada ordinal e uma distribuição global. Nenhum caminho, basename, nome de executável, PID, starttime, argumento ou conteúdo é persistido. A informação permanece agregada por candidato, sem saída adicional de terminal.

## Limites de interpretação

`APPMANAGER_APPIMAGE_MOUNT` comprova somente que o alvo executável observado estava sob um mountpoint com nome compatível com a família AppManager. Não comprova que o processo era o atualizador nem que uma atualização estava em andamento. `APPIMAGE_UPDATE_TOOL` é uma correspondência por basename allowlisted; ainda assim, uma fotografia não demonstra atividade temporal de atualização. `OTHER` não prova ausência de AppImage: significa apenas que o alvo não correspondeu aos padrões enumerados.

As categorias de executável não alteram a classificação de política e não autorizam mudança em `data/app-policy.toml`. Nenhuma política, unidade, cgroup, drop-in ou configuração do host é modificada.

## Validação e handoff

A CI #300 validou a versão anterior do coletor (Python 3.12/3.14, suíte completa, compileall e sintaxe Bash). A extensão de origem executável e suas regressões ainda precisam de CI. Após aprovação, publicar um `NEXT.sh` isolado como último commit, executando apenas o coletor 023 atualizado. O usuário deverá executar como usuário normal e enviar somente o novo relatório 027 sincronizado; não será solicitada saída terminal nem será necessário fechar AppManager, Desktop Plus ou serviços auxiliares.

A prova mutável `002_validar_dropin_app_scope.py` permanece suspensa até que a origem/finalidade dos dois scopes app-* e a preservação de suas políticas estejam compreendidas. Não ativar regra genérica nem alterar o TOML por inferência.

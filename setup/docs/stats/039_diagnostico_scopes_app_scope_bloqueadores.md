# 039 — Diagnóstico dos scopes app-* que bloqueiam a prova genérica

**Data:** 29/12/2026  
**Relatório host:** `log/info/028_validar_dropin_generico_app_scope_20261229T210458_539871Z.txt`  
**Base:** `main`, commit `58b25f7c14fa40fe655acb3c580f9cacd61a3e33`.

## Resultado observado

A execução da prova temporária retornou `RESULTADO_GLOBAL: BLOCKED` com `preflight=BLOCKED` e `error_code=EXISTING_APP_SCOPE_WOULD_CHANGE`.

O gate detectou um scope `app-*.scope` ativo cuja política efetiva não é `app-graphical.slice`/`ManagedOOMPreference=none` e que não tem um drop-in específico comprovando que sua política continuará protegida quando o drop-in genérico for carregado. A recusa aconteceu antes da criação de qualquer arquivo/diretório temporário, início de scopes de teste ou `daemon-reload`. As verificações funcionais ficaram `NOT_RUN`; limpeza ficou `NOT_REQUIRED`. Não houve alteração em catálogo, drop-ins, políticas, unidades, slices ou estado runtime.

O relatório sanitizado não identifica a unidade, por contrato. Uma auditoria 027 anterior observou a família `app-desktop-plus-*.scope` entre os scopes desconhecidos, enquanto os demais grupos observados (`uruntime-*` e `tmux-spawn-*`) não pertencem ao prefixo `app-`. Isso torna Desktop Plus uma hipótese plausível, não uma identificação conclusiva do bloqueador atual, pois a auditoria é uma fotografia anterior.

## Correção diagnóstica

A ferramenta temporária `002_validar_dropin_app_scope.py` mantém o bloqueio fail-closed, mas agora enumera todos os scopes ativos que impedem a prova e apresenta no terminal local somente:
- nome da unidade;
- `Slice` efetiva;
- `ManagedOOMPreference`;
- motivo fixo (`NO_SPECIFIC_OVERRIDE` ou `PROPERTIES_UNAVAILABLE`).

Essas identidades/propriedades ficam apenas na saída efêmera do terminal e nunca são incluídas no relatório ou em arquivo. O código de erro reportado permanece estático. Se várias unidades impedirem a prova, todas serão exibidas para orientar o encerramento normal dos aplicativos correspondentes; o script não encerra nenhum deles.

A versão major obtida por `systemctl --version` agora é propagada às falhas nas verificações subsequentes do preflight, evitando o campo incorreto `systemd_cli_major_detected: UNKNOWN` quando a versão foi lida com sucesso.

## Testes

Foram acrescentados testes para:
- preservar a major do systemd CLI quando o gate de scopes existentes falha;
- exibir o scope bloqueador na saída local;
- confirmar que o nome dinâmico não é escrito no relatório sanitizado;
- manter o código de erro allowlisted e estático.

## Estado e próximo passo

A regra genérica de produção `app-.scope.d` segue **não validada e inativa**. Não alterar o TOML, não remover exceções atuais e não modificar o drop-in OOMD da fase 06.

O `NEXT.sh` utilizado foi consumido. A aprovação da CI é obrigatória antes de publicar novo handoff isolado. Na próxima execução, revisar a saída local; fechar o aplicativo bloqueador pelo fluxo normal (sem matar processos manualmente) e executar novamente o handoff. Somente um relatório 028 integralmente `PASS`, incluindo os três cenários, preservação dos scopes existentes e do OOMD e limpeza confirmada, autorizará a implementação da regra genérica.

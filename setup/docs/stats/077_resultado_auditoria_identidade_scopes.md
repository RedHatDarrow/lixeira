# 077 — Resultado da auditoria de identidade dos scopes após app-.scope genérico

**Data:** 30/12/2026. **Branch:** main. **Commit do relatório:** e7bdc131244c5c4158a7df71a691ffdb713c5907.  
**Relatório:** `log/info/027_auditar_scopes_process_cgroups_20261230T163615_497172Z.txt`.

## Resultado geral

`RESULTADO_GLOBAL: PASS`. Foram listados 11 scopes; cinco famílias específicas foram classificadas como conhecidas e cinco candidatos sem identidade funcional foram consultados. Todas as cinco consultas systemd passaram. A correlação com processos/cgroups passou, com nove associações distribuídas entre os cinco candidatos e nenhum processo sem associação. Não houve erro de leitura, identidade PID/starttime alterada, cgroup mudado, caminho duplicado ou candidato fora dos limites.

## Política dos scopes app-*

Os dois candidatos com prefixo APP estão agora alinhados a `app-graphical.slice` / `ManagedOOMPreference=none`:

| Candidato anônimo | Família do coletor | Processos | Origem executável | Modo daemon AppManager | Política efetiva |
|---|---|---:|---|---|---|
| 01 | DESKTOP_PLUS | 1 | APPIMAGE_MOUNT | NO | APP_GRAPHICAL / NONE |
| 02 | APP_OTHER | 1 | APPIMAGE_MOUNT | YES | APP_GRAPHICAL / NONE |

Isso confirma que o default genérico resolveu os dois scopes app-* que antes estavam fora de graphical: Desktop Plus e o daemon AppManager. O candidato 02 foi identificado pela assinatura minimizada `--background-update` do serviço de segundo plano do AppManager. A assinatura confirma somente o modo de inicialização; não prova download ou instalação ativos.

**Correção de entendimento sobre o AppManager:** o daemon observado pertence ao bucket `APP_OTHER`, não à família específica `appmanager` do auditor 012. Na auditoria 012 desta sessão, houve dois `generic_scope` e zero scopes específicos AppManager. Portanto, o padrão `app-com.github.AppManager-` derivado anteriormente do desktop ID não foi observado neste snapshot. Não adicionar regra explícita com base na convenção presumida: a regra genérica já garante graphical/none ao daemon observado. O registro de aplicação AppManager no TOML permanece como metadata de grupo graphical, com arrays explícitos vazios.

## Outros candidatos preservados

| Candidato | Família/prefixo | Processos | Slice / OOM | Decisão |
|---|---|---:|---|---|
| 03 | OTHER / OTHER | 4 | APP / NONE | Sem identidade funcional; não inferir app ou regra. |
| 04 | TMUX_SPAWN / TMUX | 2 | SESSION / NONE | Manter em SESSION; não pertence ao prefixo app-. |
| 05 | APP_MANAGER_FUSE_RUNTIME / URUNTIME | 1 | APP / NONE | Runtime FUSE permanece fora do prefixo app-; não alterar. |

O runtime FUSE é distinto do daemon de atualização: seu processo associado teve modo AppManager `NO`. O candidato OTHER continua sem identidade, apesar de possuir quatro processos associados; não há evidência suficiente para reclassificá-lo. Nenhum desses três candidatos deve receber o default app-.scope por semelhança nominal.

## Privacidade e efeito host

O relatório contém apenas famílias/prefixos allowlisted, ordinais locais, estados, contagens e buckets fixos. Não grava nomes dinâmicos de unidade/processo, PIDs, starttimes, argv, caminhos, ambiente ou saída bruta. A coleta não alterou catálogo, política, manifestos, drop-ins, processos, unidades ou cgroups.

A regra genérica app-*.scope permanece a configuração vigente. Não repetir a prova temporária 002 ou a instalação 014/015; não criar override específico AppManager nem alterar o runtime FUSE.

## Próximo passo

Com a lacuna de política dos scopes app-* resolvida, a próxima etapa é revalidar a experiência prática de responsividade após a mudança, usando o coletor existente `020_observar_responsividade_readonly.py` em janela de 900 segundos e intervalo de 10 segundos. Durante uso habitual, marcadores voluntários 0–3 podem indicar percepção global de atraso/lentidão/travamento. Não gerar carga artificial, não inferir causalidade e não usar PSI/IOAccounting para retomar atribuição de I/O sem balanceamento proporcional ativo no host.

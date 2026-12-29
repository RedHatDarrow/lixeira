# 020 — Resultado da auditoria de processos Firefox e cgroup v2

**Data:** 28/12/2026 (America/Sao_Paulo)  
**Coletor:** `tools/info/022_auditar_firefox_proc_cgroups_readonly.py`  
**Execuções:** relatórios 026 gerados em 29/12/2026 UTC / 28/12/2026 local.

## Evidências

| Fotografia | Hora local | Resultado | Processos allowlisted | Slice | Unidade |
|---|---:|---|---:|---|---|
| `026_...T021753_655831Z.txt` | 23:17:53 | PASS | 1 (`FIREFOX=1`) | `APP_GRAPHICAL=1` | `FIREFOX_SERVICE=1` |
| `026_...T021834_732908Z.txt` | 23:18:34 | PASS | 1 (`FIREFOX=1`) | `APP_GRAPHICAL=1` | `FIREFOX_SERVICE=1` |

As duas fotografias tiveram zero falhas de leitura de `comm`, `stat` ou `cgroup`, zero parse inválido e zero mudança de identidade PID/starttime durante a inspeção. Não houve entrada nos buckets `FIREFOX_SCOPE`, `OTHER_SERVICE`, `OTHER_SCOPE`, `DIRECT_NO_UNIT`, `OTHER_USER_TREE`, `OUTSIDE_USER_TREE` ou `UNAVAILABLE`.

São duas observações independentes. Como PID/starttime não são persistidos, não é possível afirmar que se trata do mesmo processo nas duas fotografias.

## Interpretação do mapeamento

O bucket `FIREFOX_SERVICE` só é produzido quando o componente de unidade no cgroup corresponde a um dos templates fixos já aceitos pelo coletor 012: `app-Hyprland-firefox@…service` ou `app-Hyprland-firefox-stable@…service`. O relatório não persiste o identificador completo nem distingue a variante; nenhuma delas será presumida.

A política existente já cobre a unidade observada:

- A entrada Firefox no `app-policy.toml` usa `group=graphical`.
- Firefox não tem `service_units` nem `scope_units` explícitas.
- A fase 08 gera `app-.service.d` para o `default_group=graphical`, aplicável a unidades `app-*.service`.
- Os dois templates Firefox reconhecidos pertencem à família `app-*.service`.
- O processo foi observado em `app-graphical.slice`, consistente com a localização prevista.

Portanto, **não há lacuna de catálogo demonstrada**. Não acrescentar regra explícita de serviço, não cadastrar padrão de scope e não alterar TOML/drop-ins. Os scopes não classificados históricos continuam sem atribuição.

## Limites

O coletor 022 lê somente `comm`, `stat` e `cgroup` em `/proc`; não consulta propriedades systemd como `ManagedOOMPreference`. A evidência confirma a localização atual do processo na slice, mas não faz leitura direta dessa propriedade. Não foram lidos cmdline, ambiente, executáveis, perfil, histórico ou conteúdo do usuário. Os nomes completos de unidades, IDs, PIDs, starttimes e caminhos não foram gravados nos relatórios.

Ambos os relatórios registram ausência de controle de processos/unidades, alteração de cgroups e mudança de configuração/política. As duas execuções não causaram efeitos persistentes. Os relatórios 026 são preservados sem edição.

## Encerramento

O handoff Firefox está concluído e não exige nova coleta host. O `NEXT.sh` foi consumido e deve permanecer ausente. O próximo trabalho deverá avançar para outra lacuna funcional comprovada na fase 10/integração de launchers ou para revisão de cobertura de aplicações, sem duplicar classificadores e sem reabrir a trilha de I/O neste host.

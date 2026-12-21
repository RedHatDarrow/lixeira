# Registro de andamento 018 — preparação da validação host da fase 05

**Data:** 21/12/2026  
**Branch:** `main`  
**Commit-base revisado:** `5a3d38bb0c5bd4fcc79989c5a077197e66ac41d9`

## Implementação

Adicionados o coletor `tools/info/007_validar_fase05_readonly.py`, os testes `tests/test_info_collector_007.py` e o `NEXT.sh` na raiz. O coletor compila fontes Python em memória, executa a suíte completa e chama somente `05_memory_sysctl.py --status` e `--dry-run`, usando stdin fechado, ambiente mínimo, argumentos fixos, shell desabilitado e timeouts.

O relatório `log/info/005_fase05_validacao_somente_leitura_<timestamp>.txt` preserva apenas estados, códigos e contagens. Saídas completas, nome, UID/GID, hostname, HOME, caminhos pessoais, ambiente, processos e credenciais não são gravados. O `--status` exige ambos os arquivos aprovados presentes e íntegros; ausência ou divergência é FAIL, sem tentativa de correção.

O escopo não inclui Polkit, instalação, rollback, escrita runtime de sysctl, `sysctl --system`, Udev reload/trigger, reload/restart do systemd, reboot ou controle do zram ativo. Os modos de consulta e os testes podem criar logs/locks privados e arquivos temporários. A SPEC não precisou mudar porque nenhuma política normativa foi alterada.

## Estado e continuidade

A CI deste commit deve ser verificada antes de considerar a implementação validada. **A coleta no CachyOS não foi executada nesta etapa**; nenhum relatório host foi criado. Após pull da `main`, executar `bash NEXT.sh` como usuário normal e disponibilizar somente o relatório sanitizado para revisão.

A fase 05 permanece pendente até revisar o relatório host. A fase 07 continua bloqueada. A configuração persistente da fase 05 deve continuar como KEEP; não executar `--install` para testar.

---

**Fim do registro 018.**

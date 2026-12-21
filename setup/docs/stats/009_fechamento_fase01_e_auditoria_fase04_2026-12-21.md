# Registro de andamento 009 — fechamento diagnóstico da fase 01 e auditoria da fase 04

**Data:** 21/12/2026  
**Projeto:** `setup/` — `RedHatDarrow/lixeira`  
**Branch:** `main`  
**Commit-base:** `de647db44b319d28116cf14be70a6a85139ccf45`  
**Natureza:** fechamento de diagnóstico e auditoria de segurança da próxima migração  
**Políticas funcionais do host alteradas:** não  
**Instalação, rollback, daemon-reload ou reboot executados:** não

## 1. Fechamento da investigação user.control — fase 01

Foi executado e publicado o coletor `tools/info/005_validar_fase01_user_control_paths.py`. O relatório resultante é:

`log/info/003_fase01_user_control_completo_20261221T040633_387791Z.txt`

Coletado em UTC `2026-12-21T04:06:33+00:00`. A consulta ao systemd terminou com código zero e reportou:

- `session.slice`: `LoadState=loaded`, `ActiveState=active`, `NeedDaemonReload=no`;
- propriedades reportadas: `MemorySwapMax=0`, `CPUWeight=500`;
- `user_control_total_count=0`, incluindo contagem zero nas origens persistentes default/XDG, runtime esperada e outras origens;
- `user_control_MemorySwapMax=ABSENT` e `user_control_CPUWeight=ABSENT`;
- seis outros DropInPaths não pertencentes a `user.control`.

O coletor 005 examinou a lista completa de `DropInPaths` apresentada pelo systemd e selecionou qualquer caminho contendo um componente `user.control`, em vez de limitar a classificação aos XDG paths do processo coletor. Portanto, para o estado observado no instante do relatório, não havia drop-in `user.control` carregado e reportado para `session.slice`. A pendência de proveniência levantada pelo relatório 002 está encerrada nesse escopo temporal.

**Limites da conclusão:** o relatório não prova que nunca existiu um override, nem que não aparecerá outro no futuro. O coletor não lê os seis outros DropInPaths, e não atribui ownership a eles. Nenhum arquivo foi removido ou recriado. Não se executou `set-property`, `daemon-reload`, restart, install ou rollback. A validação anterior do código Python e dos modos somente leitura continua sendo a registrada no relatório 001; a investigação atual não constitui teste de instalação/rollback ao vivo.

O `NEXT.sh` temporário na raiz foi removido após a revisão do relatório, pois não há outra ação de host pendente para esta coleta.

## 2. Correção histórica preservada

O registro 008 corrigiu a contagem de raízes do coletor 004, preservando os registros anteriores. Esta etapa não reescreve os relatórios 001/002 nem os registros stats 001–008. A sequência cronológica continua íntegra; este documento é o primeiro registro que atualiza o estado da investigação após o relatório 003.

A validação posterior da fase 02 continua registrada em `log/migration/008_validacao_fase02_recovery_20261221T021721Z.txt`: 23 testes focados e 66 testes totais aprovados, compileall, status e dry-run aprovados. A falha transitória anterior de carregamento dos testes permanece no histórico e não é apagada.

## 3. Auditoria inicial da fase 04 — zram

Arquivo auditado: `src/04_zram_memory_tuning.sh` (395 linhas).

### Comportamento e política que devem ser preservados

O script verifica a presença e a atividade de `/dev/zram0`, lê o algoritmo ativo e a capacidade/priority para obter uma identidade estável, registra estatísticas dinâmicas apenas como informação e compara a identidade novamente ao final. Também testa `lzo-rle` e exercita o binário real `zram-generator` em uma árvore isolada, antes e depois da instalação, conferindo a unidade gerada, tamanho calculado, prioridade 100 e `discard=pages`.

A configuração aprovada deve permanecer equivalente:

```ini
# CachyOS + Hyprland desktop tuning, adapted from Omarchy 4.6.
# zram is intentionally capped at 8 GiB. No disk-swap overflow is configured
# by this project; therefore this will be the only configured swap device
# unless another swap device is added separately.
[zram0]
zram-size = min(ram / 2, 8192)
compression-algorithm = lzo-rle
swap-priority = 100
options = discard=pages
```

A configuração é persistente e só produz efeito no próximo boot. A migração não deve executar reboot, `swapoff`, reset, resize, stop ou restart do zram ativo; não deve criar swapfile nem acrescentar swap em disco.

### Bloqueios de segurança encontrados

1. O diretório `~/.local/state/hypr-setup` é criado/ajustado com `mkdir -p` e `chmod` sem validação completa de symlink, tipo, ownership e permissões de todos os ancestrais. O log é aberto por `tee` antes de existir essa validação; um caminho preexistente inadequado pode redirecionar escrita ou seguir symlink.
2. A instalação privilegiada usa `pkexec install -D` após preflight sem privilégio. A validação feita pelo processo usuário não fecha a janela de corrida: o helper root deve revalidar o destino e a cadeia de diretórios e criar de forma atômica sem substituir um arquivo que apareça entre o preflight e o commit.
3. A limpeza automática em falha compara o conteúdo esperado e solicita `pkexec rm`, mas não existe journal root-owned vinculando a reversão à identidade do arquivo criado. Conteúdo idêntico, por si só, não prova que o objeto é o mesmo arquivo criado pela transação.
4. A etapa não apresenta CLI explícito `--dry-run`, `--status` e `--rollback`. O runner atual a chama sem argumentos, portanto não consegue oferecer diagnósticos individuais em modo somente leitura e não fixa o modo de instalação no registry.
5. A árvore de teste do gerador e a verificação pós-instalação são valiosas e devem ser preservadas. A migração não pode simplificá-las sem demonstrar paridade.

### Direção da migração

Migrar a fase 04 para Python, com contrato CLI comum, testes automatizados em diretórios temporários e helper privilegiado estreito. O helper deve usar destinos fixos, validar toda a cadeia root-owned e sem symlinks, bloquear concorrência, manter journal root-owned e realizar criação no-replace. O manifesto deve distinguir CREATE/KEEP e guardar identidade do arquivo criado (incluindo dispositivo/inode, ownership, modo e hash); rollback só pode remover o objeto exato que a própria transação criou, recusando substituições ou alterações externas.

Os modos `--dry-run` e `--status` devem ser estritamente somente leitura no sistema. `--install` requer confirmação interativa explícita e Polkit quando houver CREATE. `--rollback` requer autorização e deve ser recuperável após falhas. Se o destino já existir com conteúdo exato, deve ser KEEP e não pode ser reivindicado pelo journal; se divergir ou não for seguro, abortar sem substituir.

A implementação deve preservar os testes reais de `zram-generator` em raiz isolada, a validação do merged config, os checks de algoritmo suportado e a comparação da identidade do zram ativo. Nenhum modo de diagnóstico deve alterar propriedades do host. Antes de aplicar, validar apenas paridade offline; qualquer coleta ou validação que exija dados do host deverá seguir as regras de coletores numerados e `NEXT.sh`.

## 4. Estado resultante e próximo passo

- Fase 01: migração Python concluída; testes e modos somente leitura validados previamente; investigação de origem `user.control` concluída no estado observado pelo relatório 003; nenhuma ação de limpeza/reinstalação feita.
- Fase 02: migração Python e validação documentadas; não reinstalar apenas para testar.
- Fase 04: auditoria inicial concluída; migração ainda não iniciada; os bloqueios acima devem ser tratados antes de qualquer instalação.
- `NEXT.sh`: removido; nenhum comando de host está pendente neste commit.

**Próximo passo técnico:** implementar a fase 04 em Python, com helper root transacional e CLI somente leitura, mantendo integralmente a política aprovada e sem tocar no zram atualmente ativo.

---

**Fim do registro 009.**

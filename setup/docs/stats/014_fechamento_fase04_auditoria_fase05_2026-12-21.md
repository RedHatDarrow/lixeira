# Registro de andamento 014 — fechamento da fase 04 e auditoria da fase 05

Data: 21/12/2026
Projeto: setup/ — RedHatDarrow/lixeira
Branch: main
Commit-base: 4023310188bb200960556d277ec42368fb82344c
Natureza: fechamento da validação host da fase 04 e auditoria de segurança da fase 05
Alteração de configuração do sistema: nenhuma
Install/rollback/reboot/daemon-reload/controle do zram: não executados

## 1. Validação final da fase 04

Dois relatórios independentes foram publicados pelo coletor 006:

- setup/log/info/004_fase04_validacao_somente_leitura_20261221T044633_930997Z.txt
- setup/log/info/004_fase04_validacao_somente_leitura_20261221T044833_912847Z.txt

Ambos registram os mesmos resultados:

- 41 arquivos Python compilados em memória; zero falhas.
- Suíte completa: 106 testes; exit code 0.
- 04_zram_memory_tuning.py --status: PASS.
- 04_zram_memory_tuning.py --dry-run: PASS.
- RESULTADO_GLOBAL=PASS.
- system_configuration_write_attempted=NO.
- zram_runtime_control_attempted=NO.
- pkexec_invoked=NO.
- daemon_reload_or_restart_attempted=NO.
- install_or_rollback_attempted=NO.

Os relatórios são duas execuções equivalentes, separadas por dois minutos UTC. Ambos foram preservados; nenhum deles foi editado. As saídas brutas dos subprocessos foram descartadas pelo coletor, de modo que os relatórios registram estados e códigos, não os valores internos ou caminhos do host.

Isso encerra a validação de código e dos modos somente leitura da fase 04 no CachyOS observado. Não houve instalação ou rollback; não se fez reboot nem modificação no zram ativo. A migração Python da fase 04 pode ser considerada validada no escopo: CI completo (106 testes) e status/dry-run no host.

O NEXT.sh usado para a coleta foi removido antes deste commit, pois não há comando host pendente para a fase 04.

## 2. Auditoria detalhada do Bash da fase 05

Arquivo auditado: src/05_memory_sysctl.sh (911 linhas).

### Política que não pode mudar

O componente mantém sete valores persistentes:
- vm.swappiness=1;
- vm.page-cluster=0;
- vm.watermark_boost_factor=0;
- vm.watermark_scale_factor=125;
- vm.dirty_background_bytes=67108864;
- vm.dirty_bytes=268435456;
- vm.dirty_writeback_centisecs=1500.

vm.vfs_cache_pressure=50 é uma configuração CachyOS existente, deve permanecer inalterada e não pertence ao payload gerenciado.

Os destinos fixos são:
- /etc/sysctl.d/zz-cachyos-hypr-memory.conf;
- /etc/udev/rules.d/zz-cachyos-hypr-zram-swappiness.rules.

A regra Udev reaplica swappiness=1 no evento natural de inicialização do zram0, depois da regra CachyOS /usr/lib/udev/rules.d/30-zram.rules, que define 150. O arquivo vendor nunca deve ser alterado. A instalação é persistente/next boot; não deve chamar sysctl -w, sysctl --system, udevadm trigger, swapoff ou controles de reset/restart/resize do zram. O legado executa udevadm control --reload após instalar/remover regra, sem disparar eventos. O rollback restaura runtime somente quando o valor atual ainda é igual ao target gerenciado.

### Bloqueios de segurança encontrados

1. O helper privilegiado é escrito no diretório staging do usuário e executado diretamente por pkexec /usr/bin/bash "$ROOT_HELPER". Os payloads sysctl/Udev têm hashes fixos, porém o próprio programa privilegiado não é instalado em caminho root-owned nem autenticado antes da execução. Essa fronteira não deve ser portada para Python.
2. O script cria/chmod ~/.local/state/hypr-setup e abre o log com tee antes de validar symlinks, owners, modos e todos os ancestrais. A migração deve fazer essa validação antes de qualquer log, lock ou diretório.
3. O helper valida o destino final de diretório, mas não faz uma validação homogênea de toda a cadeia de ancestrais, especialmente para os destinos fixos em /etc e /var/lib.
4. O journal formato 2 armazena hash e metadados owner/mode, mas não device/inode. Isso não prova que um arquivo com conteúdo idêntico é o mesmo objeto criado pela transação; rollback pode confundir substituição externa com ownership.
5. A instalação já tem uma boa barreira no-replace (hard-link), hashes fixos para os dois payloads, validação real com udevadm verify, inspeção da ordem e conflitos de sysctl/Udev, validação do merged config com systemd-analyze cat-config sysctl.d, snapshot dos sete sysctls e comparação da identidade de /dev/zram0. Esses checks devem ser preservados, não simplificados.

### Direção obrigatória da migração

Migrar para Python com CLI comum --dry-run, --status, --install e --rollback; recusar --auto-install. O processo principal deve continuar como usuário normal, com helper root fixo, root-owned, modo seguro, ancestry validada e ações fixas. O helper não recebe comandos ou destinos arbitrários.

O journal deve registrar CREATE/KEEP e identidade completa dos arquivos criados: device/inode, uid/gid, mode, size e SHA-256. Criar por operação atômica no-replace; conservar staging e journal PREPARED para recuperação se a execução cair entre promoção e gravação do estado COMMITTED. Rollback deve remover somente o mesmo inode que a transação criou, preservar arquivos externos mesmo quando têm conteúdo idêntico e restaurar runtime apenas quando o valor ainda coincide com o target gerenciado.

Preservar os preflights: fase 04 zram-generator configurada com lzo-rle e cap aprovada; vendor CachyOS Udev rule existe e ainda define swappiness 150 no evento zram0; inexistência de sysctl/Udev posterior que sobreponha a política; filename collisions; hash dos payloads fixos; udevadm verify; merged sysctl.d via systemd-analyze cat-config; snapshot dos sete sysctls e comparação antes/depois; identidade estável de /dev/zram0 antes/depois.

O status/dry-run deve ser estritamente de leitura no sistema, podendo escrever somente logs/locks privados e diretórios temporários. O install não deve modificar os valores runtime nem recarregar sysctl; a regra Udev pode ser recarregada sem trigger somente quando criada. Nenhuma instalação ou rollback será executado para validar a migração Python.

## 3. Estado e próximo passo

- Fase 04: validada no CI e no CachyOS (dois relatórios 004, 41 fontes, 106 testes, status/dry-run PASS).
- Fase 05: auditoria do Bash concluída; migração Python ainda não iniciada. Bloqueada até substituir a fronteira privilegiada e fortalecer o journal por inode.
- Fase 07: permanece depois da fase 05.
- NEXT.sh: removido; nenhuma ação host pendente neste commit.

Próximo passo técnico: implementar a fase 05 em Python com helper root fixo e autenticado, transação no-replace, journal por identidade e preservação integral da política sysctl/Udev.

---

Fim do registro 014.
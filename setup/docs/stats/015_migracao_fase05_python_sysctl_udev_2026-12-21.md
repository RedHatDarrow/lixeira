# Registro de andamento 015 — migração da fase 05 para Python (sysctl/Udev)

**Data:** 21/12/2026  
**Projeto:** `setup/` — `RedHatDarrow/lixeira`  
**Branch:** `main`  
**Commit-base:** `37d2d4062366e8b9e9290bee03bb622df2514522`  
**Natureza:** migração de implementação Bash para Python; atualização do runner  
**Alteração de configuração do host:** nenhuma  
**Install/rollback/reboot/udevadm reload/trigger:** não executados

## 1. Política preservada

O payload sysctl mantém os sete valores aprovados: swappiness=1, page-cluster=0, watermark_boost_factor=0, watermark_scale_factor=125, dirty_background_bytes=67108864, dirty_bytes=268435456 e dirty_writeback_centisecs=1500.

`vm.vfs_cache_pressure=50` continua sendo configuração CachyOS externa ao componente e não aparece no payload gerenciado.

O payload Udev reaplica `vm.swappiness=1` exclusivamente no evento natural de inicialização do zram0, depois da regra vendor CachyOS `30-zram.rules`, que define 150. Os dois destinos permanecem:
- `/etc/sysctl.d/zz-cachyos-hypr-memory.conf`;
- `/etc/udev/rules.d/zz-cachyos-hypr-zram-swappiness.rules`.

A configuração é persistente. A instalação não executa sysctl -w, sysctl --system, udevadm trigger, swapoff, reset, restart, resize ou reboot. A recarga de Udev só ocorre quando o arquivo managed rule é criado/removido, sem disparo de eventos.

## 2. Processo Python

Novo arquivo: `src/05_memory_sysctl.py`.

Usa `run_installer` e os modos `--dry-run`, `--status`, `--install` e `--rollback`. Recusa `--auto-install`. Valida HOME e a cadeia de diretórios privados antes de logs, locks e staging. Carrega o helper a partir de um snapshot imutável de bytes e verifica o mesmo SHA-256 antes da elevação. O processo principal permanece como usuário normal.

O preflight:
- valida os diretórios systemd/Udev e a configuração persistente da fase 04 (lzo-rle e tamanho aprovado);
- confirma a regra vendor `30-zram.rules` esperada e a ordem relativa à managed rule;
- verifica colisões e possíveis declarações sysctl/Udev posteriores;
- captura os sete sysctls runtime, preserva e confirma vfs_cache_pressure=50;
- obtém a identidade estável do zram ativo (algoritmo, tamanho e prioridade);
- verifica merged `sysctl.d` e executa `udevadm verify` na regra quando aplicável.

O `--status` e o `--dry-run` não invocam Polkit e não escrevem configuração persistente. Podem criar logs/locks privados e arquivos temporários de teste.

## 3. Helper privilegiado e transação

Novo arquivo: `src/05_memory_sysctl_helper.py`.

O helper é instalado por bootstrap autenticado com SHA-256 em
`/usr/libexec/hypr-setup/05_memory_sysctl_helper.py`, owner root, mode 0755,
uma única hard link e ancestry verificada. O bootstrap usa staging root-owned
e promoção no-replace; um helper diferente já instalado nunca é sobrescrito.

O helper aceita somente `apply <token>` e `rollback`, deriva os dois destinos
fixos do próprio código e identifica a conta invocadora via `PKEXEC_UID`.
Repete preflight de vendor zram/Udev, colisões e caminhos dentro do lock global
root-owned em `/var/lib/cachyos-hypr-setup/`.

O journal root-owned
`/var/lib/cachyos-hypr-setup/05-memory-sysctl.manifest` registra
CREATE/KEEP, device/inode/uid/gid/mode/size/SHA-256, o baseline dos sete
sysctls e o estado `udev_reload_pending`. CREATE usa staging e hard-link
atômico que falha em EEXIST. KEEP nunca é reivindicado. Rollback remove
somente o mesmo inode criado pela transação; arquivos externos, modificados
ou substituídos, inclusive por conteúdo idêntico, são preservados. A
restauração runtime é condicional: cada chave só é restaurada se seu valor
atual ainda for exatamente o target gerenciado.

## 4. Runner e compatibilidade

`src/setup.py` agora registra `05_memory_sysctl.py --install`, com
`--dry-run`/ `--status`, dependência da fase 04 e o helper no fingerprint.
O Bash `src/05_memory_sysctl.sh` foi substituído por um stub não-executável;
não existe rota de instalação paralela.

Novo teste: `tests/test_phase05.py` (13 testes isolados). A cobertura inclui
paridade de payload, parsing do merged config, CREATE/KEEP, conflito,
symlink, EEXIST, recuperação PREPARED, substituição de inode, rollback
parcial, restauração runtime condicional e recarga Udev. Os testes usam
diretórios temporários e callbacks simulados.

## 5. Validação ainda pendente

Esta etapa apenas escreveu os arquivos e atualizou o runner. O CI ainda não
executou o novo código; portanto, não se declara compileall ou testes
aprovados. Nenhum modo individual da fase 05, instalação, rollback, Polkit,
sysctl runtime ou operação Udev foi executado no host.

Próxima sequência:
1. executar o GitHub Actions para compileall e suíte completa;
2. corrigir eventuais falhas e registrar o resultado em novo stats;
3. preparar coletor numerado e `NEXT.sh` para executar somente
   `--status` e `--dry-run` no CachyOS, com relatório sanitizado;
4. não migrar a fase 07 até revisar o resultado host da fase 05.

---

**Fim do registro 015.**

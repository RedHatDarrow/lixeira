# Registro de andamento 010 — migração da fase 04 para Python (zram)

**Data:** 21/12/2026  
**Projeto:** `setup/` — `RedHatDarrow/lixeira`  
**Branch:** `main`  
**Commit-base:** `88934e6b308dbaee91232f7661dc2baa28dec006`  
**Natureza:** migração de implementação Bash para Python; alteração de código e runner  
**Política de zram alterada:** não  
**Instalação/rollback/daemon-reload/reboot no host:** não

## 1. Política funcional preservada

A configuração gerenciada continua em
`/etc/systemd/zram-generator.conf.d/99-cachyos-desktop-zram.conf` com os
mesmos valores aprovados:

- `zram-size = min(ram / 2, 8192)`;
- `compression-algorithm = lzo-rle`;
- `swap-priority = 100`;
- `options = discard=pages`.

A configuração é persistente e só passa a vigorar no próximo boot. A fase
não cria swapfile, não configura overflow em disco e não deve alterar o
dispositivo zram ativo.

## 2. Implementação

### Processo sem privilégio

`src/04_zram_memory_tuning.py` usa o contrato `run_installer` e oferece
`--dry-run`, `--status`, `--install` e `--rollback`. Valida os
ancestrais do HOME, diretórios privados e lock antes de abrir logs. Confirma
que a sessão não está executando como root, verifica `/dev/zram0` ativo,
suporte do algoritmo `lzo-rle`, tamanho e prioridade; captura estatísticas
apenas informativas. Compara a identidade estável (algoritmo, disk size e
priority) antes/depois.

Preserva o preflight do gerador: copia as raízes `/usr/lib`,
`/usr/local/lib`, `/etc` e `/run` relevantes para uma raiz isolada,
copia `/proc/meminfo` e `/proc/cmdline`, opcionalmente overlay da política
em staging, executa o binário real `zram-generator` com
`ZRAM_GENERATOR_ROOT`, confirma `dev-zram0.swap`, `Priority=100`,
`Options=discard=pages` e o tamanho de `min(ram / 2, 8192)`. Também
valida o merged config usando `systemd-analyze cat-config`.

### Helper root

`src/04_zram_memory_tuning_helper.py` limita-se a um destino e duas ações
fixas (`apply`, `rollback`). A instalação do helper usa Polkit, payload
Base64 acompanhado de SHA-256, staging root-owned e hard-link no-replace;
helper existente com conteúdo diferente é preservado e causa abort.

A transação do drop-in valida todos os diretórios ancestrais, cria o arquivo
em staging root-owned, grava journal root-owned com a identidade
(device/inode/uid/gid/mode/size/SHA-256), promove o destino via hard-link
atômico que falha se o nome já existir e registra estado committed. O
rollback só remove o destino se sua identidade continuar idêntica; arquivo
substituído, alterado ou divergente é preservado. Arquivo exato anterior à
migração é KEEP e não recebe journal nem é reivindicado.

### Integração

`src/setup.py` agora registra `04_zram_memory_tuning.py --install`,
`--dry-run` e `--status`, inclui o helper no fingerprint da fase e muda a
dependência da fase 05 para a nova identidade Python. O arquivo Bash antigo
foi reduzido a um stub de compatibilidade que não instala nem altera o host.
A suite inclui `tests/test_phase04.py` com testes isolados de política,
CREATE, KEEP, conflito, substituição de inode, symlink, corrida EEXIST e
recuperação de staging.

## 3. Limites e validação

Nenhum modo `--install` ou `--rollback` foi executado no host. Nenhum
reboot, swapoff, reset, restart, daemon-reload ou alteração do zram ativo
foi executado. A validação de código offline e a suíte completa serão
registradas quando forem executadas. A validação do host deve ser somente
leitura: compilação, testes, `--status` e `--dry-run` através de coletor
sanitizado e `NEXT.sh`; não executar instalação ou rollback para testar a
migração.

## 4. Estado e continuidade

- Fase 01: diagnóstico `user.control` concluído pelo relatório 003 para o
  estado observado; nenhuma limpeza/reinstalação.
- Fase 02: Python e testes documentados; política não reinstalada.
- Fase 04: código Python, helper root, registry e testes escritos; validação
  offline e no host ainda deve ser confirmada.
- Próxima migração de código: fase 05 (sysctl/Udev), somente após fechar a
  validação da fase 04.

---

**Fim do registro 010.**

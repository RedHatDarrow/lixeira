# Próximos passos — Port das melhorias do Omarchy 4.6 para CachyOS + Hyprland

Estes são os próximos passos do nosso projeto de portar as melhorias do Omarchy 4.6 para seu CachyOS + Hyprland, mantendo tudo reproduzível após uma formatação.

Organizei na ordem de execução, priorizando segurança e evitando reduzir a capacidade de memória antes de termos uma alternativa funcionando.

## Estado atual

### Proteção da sessão — Concluído

`MemorySwapMax=0` e `CPUWeight=500` em `session.slice`.

### Proteção de memória — Concluído

`MemoryLow=768M` nos quatro níveis da hierarquia.

### Organização dos aplicativos — Concluído

Hyprland, Noctalia, Quickshell e Kando posicionados nos slices adequados.

### Sistema de setup — Concluído

Execução única por instalação, logs e scripts idempotentes.

### Swapfile Btrfs — Pendente

Script `03_btrfs_swapfile.sh` revisado, aguardando execução manual em `dangerous/`.

## Próximas etapas

### 1. Criar o swapfile Btrfs de 8 GiB

**Próximo passo.**

Executar manualmente:

```text
~/.config/hypr/setup/dangerous/03_btrfs_swapfile.sh
```

O script deverá:

- Criar o subvolume independente `@swap`.
- Montá-lo permanentemente em `/swap`.
- Criar `/swap/swapfile` de 8 GiB.
- Configurar `/etc/fstab`.
- Ativar o swapfile com prioridade 0.
- Gerar relatório na Área de Trabalho com informações de recuperação.

O zram atual permanecerá intacto durante essa etapa.

### 2. Validar o swapfile

Verificar:

- Subvolume e montagem corretos.
- Arquivo NOCOW, pré-alocado e com assinatura válida.
- Prioridade 0 do swapfile.
- Persistência após reinicialização.
- Funcionamento simultâneo com o zram atual.

### 3. Redimensionar e otimizar o zram

Criar `04_zram_memory_tuning.sh`.

Configuração pretendida:

| Parâmetro | Valor |
|---|---:|
| Tamanho | 8 GiB |
| Algoritmo | LZO-RLE |
| Prioridade | 100 |
| Descarte | `discard=pages` |
| Overflow | Swapfile de 8 GiB, prioridade 0 |

A transição será feita por reinicialização, sem executar `swapoff` no zram atualmente utilizado.

### 4. Ajustar os parâmetros de memória do kernel

Criar `05_memory_sysctl.sh`.

Comparar e aplicar os parâmetros do Omarchy 4.6, preservando os que já estão corretamente configurados pelo CachyOS.

Principalmente:

- `vm.watermark_scale_factor`
- `vm.watermark_boost_factor`
- `vm.dirty_background_bytes`
- `vm.dirty_bytes`
- `vm.dirty_writeback_centisecs`
- `vm.swappiness`
- `vm.vfs_cache_pressure`
- `vm.page-cluster`

Não vamos substituir indiscriminadamente as configurações do CachyOS.

### 5. Avaliar o systemd-oomd

Criar `06_oomd_tuning.sh`, caso as verificações justifiquem alterações.

Objetivos:

- Detectar pressão sustentada de memória.
- Evitar encerramento desnecessário da sessão gráfica.
- Permitir que aplicativos problemáticos sejam tratados antes de comprometer o desktop.

### 6. Avaliar limites de memória para aplicativos

O Omarchy também implementa um limite dinâmico para `app-graphical.slice`, em máquinas com pelo menos 56 GiB de RAM.

Precisaremos avaliar esse mecanismo com cuidado, especialmente porque você pode executar modelos locais e aplicações pesadas.

Não aplicaremos limites que prejudiquem esses workloads.

### 7. Testes finais de desempenho

Verificar:

- PSI de memória (`/proc/pressure/memory`).
- PSI de CPU.
- Utilização e compressão do zram.
- Utilização do swapfile.
- Comportamento dos cgroups.
- Eventos de OOM.
- Responsividade do Hyprland, Noctalia, Kando e Kitty sob pressão de memória.

## Estrutura final pretendida

```text
~/.config/hypr/setup/
├── setup.sh                         # Controlador principal
├── 01_session_slice.sh              # Proteção da sessão
├── 02_session_memory_low.sh         # Proteção MemoryLow
├── 04_zram_memory_tuning.sh         # Otimização zram (planejado)
├── 05_memory_sysctl.sh              # Parâmetros do kernel (planejado)
├── 06_oomd_tuning.sh                # Política OOM (planejado)
└── dangerous/
    └── 03_btrfs_swapfile.sh         # Swapfile Btrfs (execução manual)
```

## Sequência recomendada

Vamos seguir exatamente esta ordem:

**03 → validar → reiniciar → validar → 04 → reiniciar → validar → 05 → 06 → limites de aplicativos → testes finais.**

O próximo trabalho concreto é executar o `03_btrfs_swapfile.sh`. Não mexeremos no zram antes de confirmar que o swapfile está funcionando.

E manteremos o gerenciamento dinâmico de swapfiles do BigLinux fora deste projeto.

## Regras de implementação

- Cada etapa terá seu próprio script idempotente.
- Os scripts ficarão em `~/.config/hypr/setup/`, com prefixos numéricos para definir a ordem.
- Scripts sensíveis ou potencialmente destrutivos ficarão em `dangerous/` e não serão executados automaticamente pelo `setup.sh`.
- Toda operação sensível terá verificações antes e depois, logs e instruções de reversão.
- Operações administrativas deverão usar autenticação gráfica via Polkit, sem depender de um terminal interativo.
- O `setup.sh` continuará controlando a execução única por instalação, com marcador baseado no `/etc/machine-id`.

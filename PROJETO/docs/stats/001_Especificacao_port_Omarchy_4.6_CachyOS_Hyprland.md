# Especificação de continuidade — Port de melhorias do Omarchy 4.6 para CachyOS + Hyprland

**Data do registro:** 5 de dezembro de 2026  
**Objetivo deste documento:** servir como memória de continuidade caso a conversa anterior seja encerrada ou o contexto se perca. Ele registra o objetivo, o estado confirmado, as alterações já realizadas, as decisões tomadas, os riscos e os próximos passos.  
**Idioma de trabalho:** português.  
**Convenção do usuário:** todos os comandos `systemctl` fornecidos devem incluir `--no-pager` para evitar abrir o paginador.

---

## 1. Objetivo geral

Portar seletivamente para o **CachyOS com Hyprland e UWSM** as melhorias do **Omarchy 4.6** voltadas principalmente à responsividade do desktop sob pressão de memória.

O resultado desejado é que, quando aplicativos pesados consumirem muita RAM — por exemplo, Vivaldi, aplicativos Electron, compilações ou modelos locais — os componentes essenciais da sessão gráfica continuem responsivos, evitando travamentos longos, engasgos de interface e recuperação excessiva de páginas importantes do desktop.

A estratégia não é simplesmente reduzir o uso de RAM. É organizar corretamente os processos em cgroups/systemd slices, proteger a memória e o tempo de CPU dos componentes interativos, e configurar zram/swap de forma coerente com o hardware e os workloads reais.

### Prioridades

1. Preservar a responsividade do Hyprland e da infraestrutura da sessão.
2. Proteger Noctalia, Quickshell, Kando e outros componentes interativos que sejam conscientemente colocados no grupo protegido.
3. Manter os aplicativos normais em grupos separados, sem lhes conceder proteção indevida.
4. Configurar zram e parâmetros de memória sem reduzir perigosamente a capacidade total de recuperação de memória.
5. Manter as alterações persistentes, auditáveis, idempotentes e reversíveis.
6. Automatizar a aplicação pós-formatação por meio de `~/.config/hypr/setup/setup.sh`.

---

## 2. Escopo e itens explicitamente fora de escopo

### Dentro do escopo

- cgroups v2 e slices do systemd/UWSM;
- proteção `MemorySwapMax`, `MemoryLow` e prioridade relativa de CPU;
- classificação de aplicativos por slice;
- configuração nativa do `zram-generator`;
- parâmetros sysctl relacionados à recuperação de memória;
- avaliação do `systemd-oomd`;
- organização e automação dos scripts de setup do Hyprland.

### Fora do escopo deste projeto

- **Não instalar nem portar o gerenciador dinâmico de swap do BigLinux.** O usuário decidiu deixar essa solução para outro projeto.
- Não implementar criação/remoção dinâmica de swapfiles no estilo BigLinux.
- Não importar configurações completas do Omarchy de forma cega; adaptar apenas o que fizer sentido para o CachyOS e para a organização real do UWSM.
- Não trocar o UWSM nem a forma atual de iniciar o Hyprland.
- Não aplicar limites rígidos de RAM aos aplicativos ou modelos locais sem antes discutir o impacto.

Um swapfile convencional e estático como eventual overflow ainda pode ser avaliado, porque o Omarchy utiliza um swapfile de prioridade inferior em sua arquitetura de zram. Isso **não** significa adotar o gerenciador dinâmico do BigLinux. Até agora nenhum swapfile foi criado.

---

## 3. Contexto conhecido da máquina e do ambiente

Dados confirmados pelas saídas fornecidas pelo usuário e pelo contexto desta conversa:

- Distribuição: CachyOS (Arch-based).
- Sessão: Hyprland iniciada por UWSM.
- cgroup: **v2 unificado** (`cgroup2fs`).
- Memória física: aproximadamente **58 GiB** (MemTotal informado: 61.596.772 kB, cerca de 58,7 GiB).
- Sistema de arquivos: Btrfs (confirmado em conversas anteriores; ainda falta recolher o diagnóstico de mount/subvolumes relevante para eventual swapfile estático).
- GPU: AMD integrada Cezanne/Vega, com memória compartilhada; evitar impor limites de memória a modelos locais sem conhecer seu cgroup e consumo.
- Gerenciador de serviços: systemd; gerenciador de sessão gráfica UWSM.
- O usuário executa Vivaldi, Kando, Noctalia/Quickshell, terminais e ferramentas de desenvolvimento; pode utilizar modelos locais.

### Convenção systemctl

Sempre fornecer chamadas desta forma, por exemplo:

```bash
systemctl --user --no-pager show session.slice -p MemoryLow
systemctl --no-pager status algum-servico.service
systemctl --no-pager list-units
```

Evitar omitir `--no-pager`, inclusive em scripts e exemplos.

---

## 4. Arquitetura de slices definida

A distinção fundamental é entre a infraestrutura da sessão e os aplicativos.

### Organização esperada

```text
user.slice
└── user-UID.slice
    └── user@UID.service
        ├── session.slice
        │   ├── wayland-wm@hyprland.desktop.service   # Hyprland/UWSM
        │   ├── pipewire.service                      # serviço da sessão
        │   ├── outros serviços essenciais
        │   └── session-graphical.slice                # componentes interativos escolhidos
        │       ├── Noctalia
        │       ├── Quickshell
        │       ├── Kando (unidade runapp)
        │       └── Kando (scope transitório do Electron)
        ├── app.slice
        │   └── app-graphical.slice                    # aplicativos comuns
        │       ├── Vivaldi
        │       ├── aplicativos Electron
        │       ├── Kitty (estado atual; ainda não migrado)
        │       └── outros aplicativos
        └── background.slice / outros grupos
```

`session-graphical.slice` é descendente de `session.slice`. `app.slice` é uma hierarquia separada.

### Por que Hyprland permanece em `session.slice`

Isso é intencional e correto para UWSM. O compositor é infraestrutura central da sessão e já está em `session.slice`; não deve ser movido para `session-graphical.slice`.

### Regra de segurança importante

`MemorySwapMax=0` aplicado em `session.slice` afeta seus descendentes. Assim, qualquer processo colocado em `session-graphical.slice` herda a política de não utilizar swap. Por isso, não colocar indiscriminadamente terminais que executam trabalhos pesados, compilações ou modelos locais nesse grupo. Um terminal pode ser interativo, mas seus processos filhos normalmente herdam o cgroup do terminal, salvo se forem explicitamente lançados em outro slice.

---

## 5. Estado confirmado dos processos

### Noctalia e Quickshell

O usuário alterou suas inicializações para `runapp` direcionando-as ao slice gráfico da sessão. A árvore/caminhos de cgroup confirmaram:

```text
.../session.slice/session-graphical.slice/app-Hyprland-noctalia@....service
.../session.slice/session-graphical.slice/app-Hyprland-qs@....service
```

Portanto, ambos estão corretamente posicionados.

### Kando

Kando também foi colocado em `session-graphical.slice`, mas exigiu uma solução adicional devido à integração do Electron com systemd.

Inicialização no autostart do Hyprland:

```bash
runapp --slice=session-graphical.slice kando --ozone-platform=wayland
```

O Kando/Electron cria uma unidade scope transitória própria, com nome parecido com:

```text
app-menu.kando.Kando-502779.scope
```

Inicialmente, o scope criado pelo Electron ficava em `app.slice`, enquanto os processos auxiliares ficavam na unidade `app-Hyprland-kando@....service` em `session-graphical.slice`. Isso dividia os processos da mesma aplicação entre slices diferentes.

Foi criado o drop-in:

```text
~/.config/systemd/user/app-menu.kando.Kando-.scope.d/20-session-graphical.conf
```

Conteúdo:

```ini
[Scope]
Slice=session-graphical.slice
```

Após logout/login, a verificação mostrou o processo principal em:

```text
/user.slice/user-1000.slice/user@1000.service/session.slice/session-graphical.slice/app-menu.kando.Kando-502779.scope
```

A unidade auxiliar `app-Hyprland-kando@....service` também estava em `session-graphical.slice`, contendo zygote, GPU, Network Service e renderer. A árvore confirmou as duas unidades dentro do slice protegido. **Kando está confirmado como corrigido após logout/login.**

Os atalhos existentes que enviam comandos à instância já aberta, como `kando -m rhd`, `kando -m firefox`, `kando -m ia`, `kando -m videoteca` e outros, foram mantidos. Não foi necessário alterá-los para `runapp`.

Há um script de setup para instalar o drop-in do scope do Kando:

```text
12_configurar-kando-session-slice.sh
```

O script verifica o arquivo esperado, cria-o caso não exista e não sobrescreve silenciosamente conteúdo diferente.

### Hyprland

Continua em:

```text
.../session.slice/wayland-wm@hyprland.desktop.service
```

Isso está correto; não mover.

### Vivaldi

Permanece em `app.slice/app-graphical.slice`, conforme desejado.

### Kitty

**Ainda não foi alterado.** O diagnóstico anterior mostrou o servidor Kitty em `app-Hyprland-kitty@....service` dentro de `app-graphical.slice`, e uma unidade de shell `kitty-....scope` filha dela.

Não mover o Kitty para `session-graphical.slice` sem projetar a separação dos processos que ele inicia: shell, compiladores, modelos locais e outros comandos poderiam herdar a proteção de `session.slice`. A interface do terminal é interativa, mas os trabalhos lançados nele não devem receber automaticamente `MemorySwapMax=0`.

### Rofi

Ainda não foi integrado. Foi discutido como candidato a `session-graphical.slice`, por ser um lançador interativo, mas falta revisar os comandos atuais em `~/.config/hypr` e garantir que aplicativos lançados pelo Rofi não herdem indevidamente a proteção. Não alterar sem verificar o modo/runner usado (`drun`, `run`, `combi`, `dmenu`, etc.).

---

## 6. Proteções já instaladas e verificadas

### 6.1 `session.slice`: impedir swap e priorizar CPU

Foi criado o script:

```text
~/.config/hypr/setup/01_session_slice.sh
```

Ele instalou o drop-in persistente:

```text
~/.config/systemd/user/session.slice.d/10-desktop-responsiveness.conf
```

Conteúdo esperado:

```ini
[Slice]
# Keep the desktop session out of swap.
MemorySwapMax=0

# Prioritize desktop responsiveness under CPU contention.
CPUWeight=500
```

O script também aplicou as propriedades à sessão ativa por meio de `systemctl --user set-property --runtime`.

Saída confirmada na execução:

```text
MemorySwapMax: 0
CPUWeight:     500
SUCCESS: session.slice is protected.
```

Efeito esperado:

- processos em `session.slice` e descendentes não podem usar swap;
- o peso de CPU da sessão fica elevado relativamente aos grupos irmãos durante contenção.

`CPUWeight=500` não é prioridade de tempo real nem garantia de latência; é um peso relativo de CPU.

### 6.2 `MemoryLow=768M`: proteção flexível da memória da sessão

Foi criado o script:

```text
~/.config/hypr/setup/02_session_memory_low.sh
```

O script instalado mais recente foi revisado para:

- verificar arquivos antes de chamar `pkexec`;
- pular a autenticação se os três drop-ins globais já estiverem corretos;
- instalar somente arquivos ausentes;
- nunca sobrescrever arquivo existente com conteúdo diferente;
- recuperar instalações parciais;
- usar `systemctl --no-pager` e `systemctl --user --no-pager`;
- verificar propriedades efetivas e valores de `memory.low` em cgroup v2.

Drop-ins globais criados:

1. `/etc/systemd/system/user.slice.d/20-desktop-memory-low.conf` — seção `[Slice]`.
2. `/etc/systemd/system/user-.slice.d/20-desktop-memory-low.conf` — seção `[Slice]`.
3. `/etc/systemd/system/user@.service.d/20-desktop-memory-low.conf` — seção `[Service]`.

Drop-in do systemd do usuário:

```text
~/.config/systemd/user/session.slice.d/20-desktop-memory-low.conf
```

Configuração aplicada em todos:

```ini
MemoryLow=768M
```

O script terminou com sucesso e verificou:

```text
user.slice                     MemoryLow=805306368
user-1000.slice                MemoryLow=805306368
user@1000.service              MemoryLow=805306368
session.slice                  MemoryLow=805306368
```

E leu os arquivos reais de cgroup v2, confirmando `memory.low=805306368` nos quatro níveis.

**Interpretação:** 768 MiB é proteção flexível (`MemoryLow`), não reserva rígida nem limite máximo. Não somar os quatro valores como se fossem uma reserva de 3 GiB; eles propagam a proteção pela hierarquia.

### 6.3 Segurança de execução pós-formatação

Foi criado `setup.sh`, localizado em:

```text
~/.config/hypr/setup/setup.sh
```

O autostart Lua recomendado no Hyprland é:

```lua
[[bash "$HOME/.config/hypr/setup/setup.sh"]],
```

O controlador:

- usa `/etc/machine-id` como identificador da instalação;
- guarda o marcador em `~/.local/state/hypr-setup/machine-id`;
- guarda log em `~/.local/state/hypr-setup/setup.log`;
- usa `flock` para impedir duas execuções simultâneas;
- procura arquivos `.sh` diretamente dentro da pasta `setup/`;
- executa-os em ordem de expansão do glob do Bash;
- exclui o próprio `setup.sh` pela comparação de caminho real;
- invoca cada script por `bash`, portanto não depende de bit executável;
- continua tentando os demais scripts mesmo quando um falha;
- só grava o marcador atomicamente se todos os scripts terminarem com sucesso;
- se um script falhar, não grava marcador e tenta todos novamente no próximo login.

O usuário decidiu nomear scripts com prefixo de dois dígitos (ex.: `01_`, `02_`, `12_`) para ordenação previsível. Com prefixos de largura fixa, a ordem alfabética do glob segue a ordem numérica pretendida.

Marcador baseado em `machine-id` permite detectar reinstalação mesmo quando `/home` é reutilizado, desde que a nova instalação gere um `/etc/machine-id` diferente. Se o machine-id antigo for restaurado/clonado, o controlador pode considerar que a instalação já foi concluída.

Arquivos que o usuário mostrou na pasta `setup/`:

```text
01_session_slice.sh
02_session_memory_low.sh
12_configurar-kando-session-slice.sh
setup.sh
```

### 6.4 Polkit / autenticação administrativa

Foi verificado:

- serviço `polkit` estava ativo;
- pacote `polkit` instalado;
- pacote `polkit-qt6` instalado;
- a busca por processos não encontrou agente gráfico Polkit em execução;
- `pkexec --disable-internal-agent /usr/bin/id` retornou `uid=0(root)`, mas isso por si só não prova que uma janela gráfica será exibida (pode haver credencial em cache ou outro contexto de autorização).

Foi recomendada a instalação e ativação do agente gráfico `hyprpolkitagent`, mas **não há confirmação registrada de que o usuário tenha executado/confirmado essa instalação e habilitação**.

O script `02_session_memory_low.sh` foi executado manualmente com sucesso e instalou os drop-ins globais. Entretanto, para uma execução pós-formatação via autostart sem terminal, é necessário confirmar um agente gráfico Polkit funcional, ou tratar a autenticação de outra forma. Não assumir que está resolvido.

Comandos recomendados para verificar (sempre sem pager):

```bash
systemctl --user --no-pager status hyprpolkitagent.service
pgrep -af '[h]yprpolkitagent'
```

Se for necessário instalar (após confirmar pacote/serviço existente nos repositórios da instalação):

```bash
sudo pacman -S --needed hyprpolkitagent
systemctl --user --no-pager enable --now hyprpolkitagent.service
```

Não criar regra Polkit permissiva para dispensar senha.

---

## 7. Diagnóstico atual do zram e memória — ainda NÃO modificado

Esta é a próxima área de trabalho. Até o último diagnóstico fornecido, **nenhuma mudança de zram foi aplicada**.

### 7.1 Estado atual observado

```text
zramctl:
/dev/zram0  ALGORITHM=zstd  DISKSIZE=58.7G
             DATA=1.8M      COMPR=424.9K  TOTAL=1.9M

swapon:
NAME       TYPE       SIZE   USED   PRIO
/dev/zram0 partition  58.7G  1.8M   100
```

Outros fatos:

- `/sys/block/zram0/backing_dev` = `none`;
- somente `/dev/zram0` aparece em `swapon`;
- não há swapfile/partição de swap convencional registrada;
- algoritmo ativo: `[zstd]`;
- algoritmos disponíveis incluíam `lzo-rle`, `lzo`, `lz4`, `lz4hc`, `zstd`, `deflate`.

### 7.2 Configuração do zram-generator

`systemd-analyze --no-pager cat-config systemd/zram-generator.conf` mostrou apenas:

```ini
# /usr/lib/systemd/zram-generator.conf
[zram0]
compression-algorithm = zstd
zram-size = ram
swap-priority = 100
fs-type = swap
```

Não foi mostrado override do usuário em `/etc`.

### 7.3 Parâmetros em runtime

```text
vm.swappiness                 = 150
vm.vfs_cache_pressure         = 50
vm.page-cluster               = 0
vm.watermark_scale_factor     = 10
vm.watermark_boost_factor     = 0
```

O arquivo `/usr/lib/sysctl.d/70-cachyos-settings.conf` contém, conforme `grep` fornecido:

```text
vm.swappiness = 100
vm.vfs_cache_pressure = 50
vm.page-cluster = 0
```

Há uma discrepância entre `vm.swappiness=100` no arquivo e `150` em runtime. Uma hipótese levantada anteriormente é uma regra Udev do CachyOS no caminho `/usr/lib/udev/rules.d/30-zram.rules` que ajusta swappiness ao ativar zram. **Isso ainda precisa ser confirmado lendo a regra; não editar nem mascarar a regra antes de confirmar seu conteúdo e efeitos.**

### 7.4 Decisão zram ainda pendente

A estratégia exata de zram não está decidida nem aplicada.

Foi discutida a configuração do Omarchy para máquinas com muita RAM, com zram limitado a 8 GiB e LZO-RLE. Também foi discutida uma camada de swap convencional de prioridade inferior, utilizada pelo Omarchy.

A conversa teve afirmações contraditórias sobre o `swappiness` final do Omarchy (foram mencionados 1 e 150 em momentos diferentes). **Não assumir nenhum desses valores sem reabrir/verificar os arquivos oficiais da mesma versão/tag/commit do Omarchy 4.6.** A política final deve ser confirmada no source oficial antes de portar.

Não aplicar `swappiness=1` ou `150` apenas com base nas mensagens anteriores. O valor atual de runtime no CachyOS é 150.

### 7.5 Por que não reduzir o zram imediatamente

O zram é atualmente a única swap do sistema. Reduzi-lo de 58,7 GiB para 8 GiB sem fornecer uma estratégia alternativa reduziria substancialmente a capacidade total de swap.

Não executar `swapoff`, não reiniciar/recriar zram em uso e não aplicar o override de 8 GiB até que a capacidade de recuperação de memória e eventual overflow estejam deliberados.

O usuário decidiu explicitamente deixar o gerenciador dinâmico de swapfiles do BigLinux para outro projeto. Não instalar esse daemon nem replicar seu esquema automático.

---

## 8. Próximo diagnóstico solicitado — ainda não respondido

O último bloco de diagnóstico solicitado ao usuário foi este. A saída ainda não foi fornecida. Retomar por ele antes de criar `03_zram_memory_tuning.sh`:

```bash
echo '========== UDEV ZRAM =========='
cat /usr/lib/udev/rules.d/30-zram.rules

echo
echo '========== ZSWAP =========='
cat /sys/module/zswap/parameters/enabled 2>/dev/null

echo
echo '========== ROOT FILESYSTEM =========='
findmnt -no SOURCE,FSTYPE,OPTIONS /

echo
echo '========== ESPACO DISPONIVEL =========='
df -h /

echo
echo '========== BTRFS USAGE =========='
btrfs filesystem usage -T /

echo
echo '========== SUBVOLUMES =========='
btrfs subvolume list /

echo
echo '========== SWAP ATUAL =========='
swapon --show --output NAME,TYPE,SIZE,USED,PRIO
```

Esse diagnóstico deve esclarecer:

- se a regra Udev realmente impõe `swappiness=150` e/ou desativa Zswap;
- se Zswap está habilitado;
- qual é o mount de root e suas opções Btrfs;
- quanto espaço existe no filesystem;
- layout e espaço do Btrfs;
- confirmação do estado de swap.

Todos os comandos `systemctl` que forem adicionados ao diagnóstico devem incluir `--no-pager`.

---

## 9. Plano de trabalho restante

### Etapa 3 — zram e política de memória

Após o diagnóstico pendente:

1. Conferir os arquivos oficiais do Omarchy 4.6 e fechar a configuração correta para a faixa de RAM da máquina, resolvendo a divergência sobre swappiness.
2. Decidir se haverá swapfile convencional estático de prioridade inferior. BigLinux dinâmico está fora de escopo.
3. Se não houver overflow, avaliar cuidadosamente a consequência de limitar zram a 8 GiB. Não copiar cegamente a configuração Omarchy que pressupõe swapfile.
4. Criar `03_zram_memory_tuning.sh` como script idempotente, com backups, verificações e sem tocar no zram ativo durante uma sessão.
5. Preferir gravar configuração persistente e aplicar após reboot se a transição exigir recriar zram.
6. Criar override próprio em `/etc` para o zram-generator, sem editar `/usr/lib/systemd/zram-generator.conf`.
7. Resolver a origem real do swappiness 150 antes de instalar sysctl/udev override.
8. Não deixar configurações duplicadas e conflitantes entre CachyOS, sysctl e Udev.

### Etapa 4 — systemd-oomd

O `systemd-oomd` estava `active` no diagnóstico inicial, mas seus limites efetivos não foram confirmados. Investigar:

- `oomctl` e estado de pressure;
- unidades/slices monitoradas;
- `ManagedOOMMemoryPressure` e propriedades relevantes;
- configurações efetivas em `oomd.conf`;
- interação com os slices protegidos.

Só então decidir se replicar os ajustes Omarchy. Não aplicar limites agressivos nem configurar o OOM killer às cegas.

### Etapa 5 — limites dos aplicativos gráficos (opcional)

Foi mencionado um ajuste Omarchy para máquinas com pelo menos 56 GiB, com um `MemoryMax` dinâmico em `app-graphical.slice` deixando cerca de 11 GiB fora dos aplicativos gráficos. Isso ainda é apenas uma pista para investigar; não foi aplicado.

Antes de adotar:

- revisar a implementação exata e atual no Omarchy;
- identificar onde modelos locais e processos pesados são executados;
- preservar espaço suficiente para GPU integrada/UMA, sistema e sessão;
- avaliar se `MemoryMax` em `app-graphical.slice` limita workloads que o usuário deseja executar;
- considerar OOM local do cgroup e encerramento de processos.

Não assumir que `RAM - 11 GiB` é automaticamente a melhor regra neste computador.

### Etapa 6 — outros aplicativos interativos

- Rofi: possível colocação em `session-graphical.slice`, mas investigar como seus modos iniciam aplicativos para evitar que aplicativos filhos herdem proteção indevida.
- Kitty: ainda está em `app-graphical.slice`. Não movê-lo inteiro sem um projeto para separar a interface dos processos/shells que executam dentro dele.

---

## 10. Requisitos para todos os scripts futuros

Todos os scripts em `~/.config/hypr/setup/` devem seguir estas regras:

1. Ser idempotentes: segunda execução não cria duplicação nem altera estado correto.
2. Não sobrescrever arquivos existentes que tenham conteúdo diferente sem avisar e parar.
3. Usar arquivos de override/drop-in em `/etc` ou `~/.config`, sem editar arquivos de fornecedor em `/usr/lib`.
4. Fazer preflight e validar dependências antes de alterar.
5. Manter operações privilegiadas pequenas e explícitas, via `pkexec` quando necessário.
6. Verificar o resultado efetivo, não apenas a presença dos arquivos.
7. Usar `--no-pager` em todos os comandos `systemctl`.
8. Não reiniciar ou desativar dispositivos zram durante uso normal sem um procedimento seguro.
9. Registrar mensagens compreensíveis e retornar código de saída diferente de zero em falha.
10. Se a operação exigir reboot, explicar claramente; não fingir que a configuração já está ativa.
11. Criar backups antes de mudanças em arquivos existentes quando uma modificação for realmente necessária.
12. Evitar dependências externas desnecessárias.

### Política de autenticação

O `setup.sh` é iniciado pelo autostart do Hyprland e não tem necessariamente um terminal interativo. Scripts que precisam de root não podem pressupor que o usuário poderá digitar senha em stdin/TTY.

O agente gráfico Polkit recomendado para Hyprland é `hyprpolkitagent`, mas sua instalação/habilitação ainda deve ser confirmada. O `02_session_memory_low.sh` pula `pkexec` quando os drop-ins de sistema já existem e estão corretos; numa instalação nova, precisará de autorização para criá-los.

Não criar regra para conceder root sem autenticação.

---

## 11. Estado dos arquivos de setup

Pasta definida pelo usuário:

```text
~/.config/hypr/setup/
```

Arquivos mostrados pelo usuário:

```text
01_session_slice.sh
02_session_memory_low.sh
12_configurar-kando-session-slice.sh
setup.sh
```

O arquivo de instalação de Kando foi originalmente criado/baixado com o nome `configurar-kando-session-slice.sh`, mas o usuário renomeou para `12_configurar-kando-session-slice.sh` dentro da pasta de setup.

### Controle geral

```text
~/.local/state/hypr-setup/machine-id
~/.local/state/hypr-setup/setup.log
~/.local/state/hypr-setup/setup.lock
```

### Drop-ins persistentes já criados

```text
~/.config/systemd/user/session.slice.d/10-desktop-responsiveness.conf
~/.config/systemd/user/session.slice.d/20-desktop-memory-low.conf
~/.config/systemd/user/app-menu.kando.Kando-.scope.d/20-session-graphical.conf

/etc/systemd/system/user.slice.d/20-desktop-memory-low.conf
/etc/systemd/system/user-.slice.d/20-desktop-memory-low.conf
/etc/systemd/system/user@.service.d/20-desktop-memory-low.conf
```

### Arquivos ainda não criados

```text
03_zram_memory_tuning.sh
04_systemd_oomd.sh              # nome/ordem provisórios; não criar antes de investigar
Rofi/Kitty tuning               # ainda sem script definido
```

---

## 12. Referências oficiais e pontos de partida

As fontes devem ser reabertas e verificadas antes de copiar valores exatos, especialmente porque houve uma divergência anterior nas mensagens sobre `vm.swappiness` do Omarchy.

- Notas do Omarchy 4.6: https://omarchy.org/news/2026/12/omarchy-4-6/
- Repositório Omarchy: https://github.com/basecamp/omarchy
- PR Omarchy citado durante a conversa para proteção de sessão/CPU: https://github.com/basecamp/omarchy/pull/20048
- PR citado para configuração zram: https://github.com/basecamp/omarchy/pull/20033
- PR citado para proteção MemoryLow: https://github.com/basecamp/omarchy/pull/20426
- PR citado para limite de aplicativos em máquinas de muita RAM: https://github.com/basecamp/omarchy/pull/20437
- Documentação systemd.resource-control: https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html
- Documentação do zram-generator: https://github.com/systemd/zram-generator
- Documentação kernel cgroup v2: https://docs.kernel.org/admin-guide/cgroup-v2.html
- Hyprpolkitagent: https://github.com/hyprwm/hyprpolkitagent

Os PRs acima são referências que foram citadas durante a investigação; validar conteúdo, branch, merge e relação com o release 4.6 antes de tratá-los como fonte normativa.

---

## 13. Instruções para retomar a conversa

Ao retomar a partir deste documento:

1. Ler esta especificação inteira.
2. Não pedir novamente informações já registradas.
3. Reconhecer que `01_session_slice.sh`, `02_session_memory_low.sh` e a configuração Kando já foram instalados e verificados.
4. Não refazer as etapas 1 e 2, a menos que o usuário reporte problema.
5. Não mexer no zram ativo ainda.
6. Pedir/usar a saída do diagnóstico pendente da seção 8.
7. Revalidar diretamente os arquivos oficiais do Omarchy 4.6, especialmente a questão do swappiness.
8. Construir o próximo script como `03_zram_memory_tuning.sh`, mas somente depois de decidir como preservar a capacidade de swap/overflow e de revisar a regra Udev do CachyOS.
9. Não introduzir o gerenciador do BigLinux nem swapfiles dinâmicos.
10. Em todos os comandos `systemctl`, usar `--no-pager`.

**Estado resumido:** proteção de sessão (`MemorySwapMax=0`, `CPUWeight=500`) concluída; proteção flexível `MemoryLow=768M` concluída e verificada em quatro níveis; Noctalia, Quickshell e Kando em `session-graphical.slice`; zram ainda na configuração original do CachyOS e próxima etapa pendente de diagnóstico/planejamento seguro.

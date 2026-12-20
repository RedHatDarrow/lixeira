# 012 — Fase 07: preparação de `app-interactive.slice`

**Data do registro:** 2026-12-11  
**Estado:** script preparado; ainda não executado no CachyOS real.  
**Próxima ação:** revisar a saída de `07_app_interactive_slice.sh --dry-run` antes de autorizar `--install`.

Este registro continua o estado descrito em `LOG/011_estado_atual_projeto_2026-12-09.md`. A fase 06 permanece instalada e não deve ser refeita sem motivo.

---

## 1. Objetivo da fase 07

Criar a slice filha `app-interactive.slice` dentro de `app.slice`, com prioridade relativa de memória, CPU e I/O para as aplicações interativas. Esta etapa cria e valida a infraestrutura de recursos; **não classifica nem move aplicações**. A classificação será responsabilidade da fase 08, através de `data/app-policy.toml` e dos drop-ins gerados por `08_app_policy.py`.

Aplicativos previstos para a categoria interativa incluem Rofi, Kando, Kitty, Ghostty e Dolphin. A lista efetiva será mantida no catálogo, não neste script.

## 2. Configuração proposta

O script cria dois drop-ins no gerenciador do usuário.

### 2.1 Alocação pai em `app.slice`

Caminho:

```text
~/.config/systemd/user/app.slice.d/20-desktop-interactive-memory.conf
```

Conteúdo:

```ini
[Slice]
MemoryLow=512M
```

Esse valor fornece o orçamento de proteção flexível da árvore de aplicativos, necessário para dar suporte à proteção do filho interativo.

### 2.2 Slice interativa

Caminho:

```text
~/.config/systemd/user/app-interactive.slice.d/20-desktop-responsiveness.conf
```

Conteúdo:

```ini
[Slice]
MemoryLow=512M
CPUWeight=300
IOWeight=300
```

Interpretação:

- `MemoryLow=512M`: proteção de memória best-effort, não reserva rígida nem limite máximo.
- `CPUWeight=300`: peso relativo 3x o peso padrão 100 entre slices irmãs sob `app.slice`, quando há contenção de CPU. Não é prioridade de tempo real nem reserva de núcleos.
- `IOWeight=300`: peso relativo de I/O. O valor pode ser armazenado mesmo quando o dispositivo não fornece enforcement proporcional.

Os números são uma configuração inicial conservadora para a categoria, não uma afirmação de que o kernel reservará exatamente 512 MiB ou triplicará o throughput.

## 3. Limitação importante de `MemoryLow`

Os registros anteriores confirmam `MemoryLow=768M` em `user.slice`, `user-1000.slice`, `user@1000.service` e `session.slice`. A nova configuração pede 512 MiB para `app.slice` e 512 MiB para o filho interativo.

Esses valores são proteções hierárquicas best-effort, não reservas que possam ser somadas. Os pedidos nas slices irmãs `session.slice` (768 MiB) e `app.slice` (512 MiB) excedem o `MemoryLow` de 768 MiB no ancestral `user@1000.service`. Em caso de sobrecompromisso, o kernel distribui a proteção efetiva proporcionalmente ao uso dos descendentes. Portanto, a configuração de 512 MiB é um alvo local; a proteção efetiva pode ser menor. O script mostra os valores `memory.low` ao longo da hierarquia e deixa essa limitação explícita.

O script apenas lê os valores dos ancestrais system-manager. Não altera `user.slice`, `user-1000.slice`, `user@1000.service` ou `session.slice`.

## 4. Compatibilidade com a fase 06

A fase 06 foi concluída e instalada com sucesso em 2026-12-09. O script 07 confirma antes de prosseguir:

- `app.slice` continua com `ManagedOOMSwap=auto` e `ManagedOOMMemoryPressure=kill`;
- limite de pressão continua em 60%;
- duração local continua em 10 segundos;
- `oomctl` continua mostrando somente `app.slice` como monitor de pressão na árvore do UID atual;
- não há cgroups dessa árvore monitorados por swap.

`app-interactive.slice` deve permanecer com `ManagedOOMSwap=auto` e `ManagedOOMMemoryPressure=auto`. O script **não** aplica `ManagedOOMPreference=avoid` à slice. A preferência `avoid` é configurada por unidade concreta na fase 08, pois não deve ser presumida como recursiva.

A fase 07 não altera nem reescreve os três drop-ins da fase 06.

## 5. Controladores e I/O

O script verifica cgroup v2 unificado e se `cpu`, `io` e `memory` estão disponíveis e habilitados no subtree do user manager. Também confirma que os ancestrais de memória do gerenciador do sistema têm pelo menos 512 MiB de `MemoryLow`, sem modificá-los.

`IOWeight` exige suporte de enforcement proporcional no dispositivo, normalmente BFQ ou IOCost habilitado. Os diagnósticos anteriores do sistema encontraram o NVMe `nvme0n1` com `kyber` e `io.cost.qos`/`io.cost.model` sem configuração ativa. Nessa condição, o peso ficará configurado, mas não representa uma garantia de prioridade proporcional no NVMe. Dispositivos BFQ podem aplicar os pesos. O script identifica e informa os schedulers vistos, mas não troca scheduler nem ativa/configura IOCost.

A investigação posterior de latência de I/O e dos workers KIO do Dolphin permanece fora da fase 07.

## 6. Escopo e salvaguardas do script

Arquivo:

```text
07_app_interactive_slice.sh
```

O script tem `# setup-runner: manual` e oferece:

- `--dry-run` (padrão): valida os pré-requisitos e apresenta os dois drop-ins;
- `--install`: instala os arquivos, faz `systemctl --user --no-pager daemon-reload`, inicia a slice vazia para verificar os cgroups e confirma propriedades efetivas;
- `--status`: mostra manifesto, arquivos, propriedades e cgroup v2;
- `--rollback`: remove somente arquivos criados por ele e que ainda correspondam exatamente ao conteúdo esperado.

Salvaguardas:

- exige execução como usuário regular, não root;
- verifica a versão do systemd e cgroup v2;
- exige `cpu`, `io` e `memory` delegados ao user manager;
- confirma a fase 06 antes de qualquer alteração;
- não sobrescreve arquivos existentes que tenham conteúdo diferente ou sejam symlinks;
- verifica configurações externas preexistentes de `MemoryLow`, `CPUWeight` e `IOWeight` antes de tentar gerenciá-las;
- cria os arquivos por instalação atômica sem sobrescrita;
- registra um manifesto `FORMAT=1` com ações `CREATE`/`KEEP` e hashes;
- realiza rollback dos arquivos próprios se a aplicação ou verificação falhar;
- não move ou inicia aplicativos, exceto iniciar a slice vazia para tornar seu cgroup verificável;
- não altera `MemoryMax`, `MemoryHigh`, `MemoryMin`, `MemorySwapMax`, `CPUQuota`, propriedades OOMD, arquivos vendor, configurações de sistema, launchers ou o catálogo.

## 7. Validação feita nesta preparação

- `bash -n 07_app_interactive_slice.sh`: aprovado.
- `systemd-analyze verify` em unidades `.slice` temporárias contendo os valores de `MemoryLow`, `CPUWeight` e `IOWeight`: aprovado.
- `systemd-analyze verify` também foi executado com os dois drop-ins nos respectivos diretórios temporários: aprovado.
- Não foi executada instalação real nem foram alteradas configurações do sistema nesta preparação.
- ShellCheck não foi executado porque não estava disponível no ambiente de trabalho.

As validações estáticas e temporárias não substituem o `--dry-run` no CachyOS nem a verificação das propriedades efetivas após a instalação.

## 8. Próximos comandos no CachyOS

Copiar o script para `~/.config/hypr/setup/` e executar:

```bash
cd ~/.config/hypr/setup
bash -n 07_app_interactive_slice.sh
bash 07_app_interactive_slice.sh --dry-run
```

Enviar a saída completa para revisão. **Não executar `--install` antes da revisão do dry-run.** Se o dry-run confirmar os controladores, ancestrais de memória e fase 06, a instalação será explicitamente autorizada em etapa posterior:

```bash
bash 07_app_interactive_slice.sh --install
```

Após sucesso, conferir:

```bash
bash 07_app_interactive_slice.sh --status
```

A fase 08 poderá então usar `app-interactive.slice` como destino válido para as unidades reais registradas no catálogo.

---

## 9. Estado resumido ao fim deste registro

- Fases 01, 02, 04 e 05: instaladas conforme os registros anteriores.
- Fase 06: instalada e verificada; não refazer sem necessidade.
- Fase 07: script criado e validado estaticamente; **ainda não instalado**.
- Fase 08: catálogo central `data/app-policy.toml` e ferramenta `08_app_policy.py`; não instalar políticas antes de 07.
- Fases 09–10: ainda pendentes.
- Script 12 de Kando: configuração legada precisa ser migrada na fase 09; não executar novamente sem revisar o marcador/manual e o destino atual.

**Ponto de continuidade:** revisar o `--dry-run` de `07_app_interactive_slice.sh` no CachyOS. Manter a sequência: 07 → 08 → 09 → 10.

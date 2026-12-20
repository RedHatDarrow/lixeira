# 013 — Teste de proteção MemoryLow de 4 GiB (12/12/2026)

Este registro substitui, para o teste atual, os valores de 768 MiB da fase 02 e a proposta inicial de 512 MiB da fase 07. Não altera a política OOMD da fase 06.

## 1. Configuração aprovada para o teste

### Ancestrais no gerenciador do sistema

| Unidade | MemoryLow |
|---|---:|
| `user.slice` | 4 GiB |
| `user-<UID>.slice` | 4 GiB |
| `user@<UID>.service` | 4 GiB |

### Slices no gerenciador do usuário

| Unidade | MemoryLow | Observação |
|---|---:|---|
| `session.slice` | 1 GiB | Protege a subárvore da sessão. |
| `session-graphical.slice` | 1 GiB | Filho de `session.slice`; o valor não é adicionado ao pai. |
| `app.slice` | 2 GiB | Orçamento pai para os dois filhos de aplicativos. |
| `app-graphical.slice` | 1 GiB | Proteção de aplicativos gráficos comuns. |
| `app-interactive.slice` | 1 GiB | Proteção de aplicativos interativos; mantém `CPUWeight=300` e `IOWeight=300`. |

Os quatro alvos solicitados de 1 GiB são `session.slice`, `session-graphical.slice`, `app-graphical.slice` e `app-interactive.slice`. Como há aninhamento, não são quatro reservas independentes no nível de `user@<UID>.service`: `session-graphical.slice` é filho de `session.slice`, enquanto as duas slices de aplicativos são filhas de `app.slice`. Por isso, `app.slice` precisa de 2 GiB; no nível imediatamente abaixo de `user@<UID>.service`, os dois ramos explicitamente alocados somam 3 GiB (`session.slice` 1 GiB + `app.slice` 2 GiB). O orçamento de 4 GiB nos ancestrais evita que eles sejam o gargalo e deixa 1 GiB de proteção não distribuída para outros filhos do gerenciador do usuário.

`MemoryLow` é proteção flexível (*best effort*), não reserva física nem limite de consumo. A eficácia continua sujeita a disponibilidade global de memória e aos ancestrais.

## 2. Kando

A decisão atual é classificar Kando em `app-graphical.slice`, não em `session-graphical.slice` nem em `app-interactive.slice`.

**Evidência do relatório:** o arquivo `session-memory-20261212-101603.zip` contém para `app-menu.kando.Kando-1505.scope` o caminho:

```text
.../user@1000.service/session.slice/session-graphical.slice/app-menu.kando.Kando-1505.scope
```

Portanto, apesar da intenção atual, o Kando ainda estava em `session-graphical.slice` durante a coleta. A entrada `kando` em `data/app-policy.toml` foi alterada para o grupo `graphical`, abrangendo tanto `app-Hyprland-kando@.service` quanto `app-menu.kando.Kando-.scope`.

O gerador `08_app_policy.py` já conhece o drop-in legado exato `20-session-graphical.conf` e o remove transacionalmente durante `sync --install`, depois de gerar a política do catálogo. A aplicação da nova `Slice=` ocorre quando a unidade é criada novamente; reiniciar o Kando após a sincronização será necessário para verificar o novo cgroup. Ao entrar em `app-graphical.slice`, Kando também passa a ficar dentro da árvore `app.slice` monitorada pela fase 06; com `ManagedOOMPreference=none`, ele continua elegível à seleção normal do systemd-oomd, diferentemente de quando estava na árvore `session.slice`.

O script `12_configurar-kando-session-slice.sh` foi marcado como manual/desativado, pois reinstalava a classificação antiga.

**Atenção:** a fase 08 ainda identifica Dolphin, Ghostty e Rofi como aplicativos prioritários sem unidade mapeada. A instalação normal do catálogo permanece bloqueada até resolver esses mapeamentos. Não contornar essa proteção com uma instalação geral parcial sem antes revisar o efeito da regra genérica `app-.service.d`.

## 3. Arquivos modificados

- `02_session_memory_low.sh`: novo teste de 4 GiB nos ancestrais e 1 GiB nas duas slices da sessão. Cria drop-ins `30-*` posteriores, preservando os arquivos `20-*` de 768 MiB para rollback simples.
- `07_app_interactive_slice.sh`: passa a configurar `app.slice=2G`, `app-graphical.slice=1G` e `app-interactive.slice=1G`; mantém os pesos relativos 300 da slice interativa; preserva a verificação da fase 06.
- `data/app-policy.toml`: Kando passa para `graphical`.
- `12_configurar-kando-session-slice.sh`: desativado para impedir que o script legado retorne Kando à sessão.

Os scripts 02 e 07 são manuais e começam em `--dry-run`. Nenhuma configuração foi instalada por este registro.

## 4. Ordem de teste

1. Revisar e instalar os ancestrais/sessão:

   ```bash
   bash 02_session_memory_low.sh --dry-run
   bash 02_session_memory_low.sh --install
   bash 02_session_memory_low.sh --status
   ```

2. Revisar e instalar as slices de aplicativos:

   ```bash
   bash 07_app_interactive_slice.sh --dry-run
   bash 07_app_interactive_slice.sh --install
   bash 07_app_interactive_slice.sh --status
   ```

3. Validar o catálogo sem instalar ainda:

   ```bash
   python3 08_app_policy.py validate
   python3 08_app_policy.py sync --dry-run
   ```

4. Resolver os mapeamentos pendentes de Dolphin, Ghostty e Rofi antes de `sync --install`. Depois da instalação, recriar/reiniciar Kando e confirmar `Slice=app-graphical.slice` e seu `ControlGroup`.

5. Repetir a coleta por uma hora e conferir `memory.events:low`, PSI, refaults e os quatro níveis de consumo.

## 5. Rollback

As fases 02 e 07 têm rollback limitado aos drop-ins `30-*` criados por elas:

```bash
bash 07_app_interactive_slice.sh --rollback
bash 02_session_memory_low.sh --rollback
```

Os drop-ins antigos `20-*`, incluindo o `MemoryLow=768M` previamente testado, são preservados. O rollback da fase 08, caso seja instalada posteriormente, deve ser realizado pelo próprio gerador (`sync --rollback`).

# 018 — Auditoria funcional pós-fase 08

**Data:** 12/12/2026  
**Estado:** auditoria funcional concluída; próxima etapa: saneamento do código.  
**Relação com os registros anteriores:** este documento complementa `017_08_aplicado.md` e registra as verificações posteriores. Os estados antigos de `016` e `017` são históricos quando diferirem das capturas descritas aqui.

## 1. Resultado da fase 08

A fase 08 está instalada e funcional no sistema. O catálogo `data/app-policy.toml` valida **10 aplicativos e 3 grupos**. `sync --status` confirmou os **9 drop-ins gerenciados** como `[MANTER]`, com manifesto válido e última transação `committed=True`.

As capturas atuais confirmaram `Slice=` e `ControlGroup=` coerentes para os serviços principais:

| Unidade/aplicativo | Destino efetivo | Resultado |
|---|---|---|
| Dolphin | `app-interactive.slice` | OK |
| Ghostty | `app-interactive.slice` | OK |
| Kando (serviço e scope) | `app-interactive.slice` | OK |
| Kitty (serviço e scope filho) | `app-interactive.slice` | OK |
| Noctalia | `session-graphical.slice` | OK |
| Quickshell | `session-graphical.slice` | OK |
| Rofi (`SUPER+S` e `SUPER+SHIFT+S`) | `app-interactive.slice` | OK |

Os dois atalhos do Rofi criaram instâncias `app-Hyprland-rofi@…service`; ambas apresentaram `ControlGroup` em `app-interactive.slice` e `ManagedOOMPreference=avoid`.

**Observação sobre scopes:** o scope filho do Kitty está na slice interativa, mas sua propriedade observada `ManagedOOMPreference` é `none`, enquanto a unidade principal do Kitty usa `avoid`. Scopes adicionais de Vivaldi e Chromium também foram observados em `app.slice`; sua cobertura/classificação deve ser considerada em uma revisão posterior de scopes. Essas observações não invalidam a confirmação dos serviços principais da fase 08.

## 2. Memória e prioridades

Os valores de `MemoryLow` foram confirmados tanto nas propriedades do systemd quanto diretamente nos arquivos de cgroup:

| Unidade | Valor efetivo |
|---|---:|
| `user.slice`, `user-1000.slice`, `user@1000.service` | 4 GiB cada |
| `session.slice`, `session-graphical.slice` | 1 GiB cada |
| `app.slice` | 2 GiB |
| `app-graphical.slice`, `app-interactive.slice` | 1 GiB cada |

Na `app-interactive.slice`, `CPUWeight=300` e `IOWeight=300` foram confirmados nos valores efetivos dos controladores (`cpu.weight=300` e `io.weight` com peso 300).

### Política de I/O mantida

O NVMe `nvme0n1`, que contém `/` e `/home`, está usando o scheduler `none`. BFQ está disponível no kernel, mas não está ativo no NVMe; IOCost está compilado, porém não foi configurado para esse dispositivo. Portanto, a eficácia proporcional de `IOWeight` no NVMe atual não foi comprovada.

**Decisão do projeto:** manter `IOWeight=300` em `app-interactive.slice` e as demais regras existentes. A política é intencional e portátil para hardware futuro compatível com BFQ ou IOCost. Não trocar o scheduler, habilitar IOCost nem remover/alterar os pesos nesta etapa.

## 3. systemd-oomd e UID 942

`systemd-oomd` está ativo. O monitor agregado de pressão de memória da árvore de aplicativos do usuário 1000 está em `app.slice`, com limite de 60% por 10 segundos. O monitor de `/system.slice` (80% por 30 segundos) é independente e permanece fora da política específica do usuário.

Não foi observado monitor de swap para a árvore do usuário 1000. O UID 942 foi identificado como a conta `greeter` do greetd. `user@942.service` está inativo e os diretórios `/sys/fs/cgroup/user.slice/user-942.slice` e `user@942.service` não existem. Apesar disso, `oomctl dump` ainda lista caminhos antigos de monitoramento de swap sob `user-942`; são referências sem cgroups correspondentes presentes, não evidência de uma sessão greeter ativa.

## 4. Decisões e escopo preservados

- A árvore Lua e os lançamentos configurados nela são considerados concluídos; não alterar nesta etapa.
- Não reinstalar a fase 08 nem modificar os nove drop-ins já aprovados.
- Manter as políticas atuais de `MemoryLow`, `CPUWeight`, `IOWeight` e OOMD.
- O estudo de BFQ/IOCost no NVMe permanece adiado.
- As fases 09 e 10 permanecem futuras, conforme o planejamento anterior.

## 5. Próxima etapa — saneamento do código

A auditoria funcional está encerrada. Antes de qualquer correção, preservar as políticas já instaladas e limitar as alterações aos pontos de consistência identificados:

1. **`06_oomd_tuning.sh` / `setup.sh`:** restaurar o tratamento manual da fase 06 e o modo dry-run por padrão. A cópia revisada não contém o marcador `setup-runner: manual` e usa `MODE=${1:-install}`, divergindo da decisão registrada nos LOGs anteriores.
2. **`07_app_memory_slices.sh`:** atualizar comentários e mensagens ainda classificando Kando em `app-graphical.slice`; a classificação vigente é `app-interactive.slice`.
3. **`01_session_slice.sh`:** padronizar as chamadas `systemctl` com `--no-pager`.
4. **`08_app_policy.py`:** ampliar a validação para conferir o `ControlGroup` efetivo em relação à slice esperada, e não apenas a propriedade configurada `Slice=`.

Nenhuma dessas correções foi aplicada durante a auditoria. O objetivo da próxima etapa é melhorar a segurança e a precisão da manutenção sem alterar o comportamento das regras já aprovadas.

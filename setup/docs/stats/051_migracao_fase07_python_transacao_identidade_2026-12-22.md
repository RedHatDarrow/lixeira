# Registro de andamento 051 — migração Python da fase 07 com transação por identidade

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `6c5d068636d42ab7c7434d8cf2623eae75699f65`  
**Validação CI:** pendente

## 1. Política preservada

O novo `src/07_app_memory_slices.py` mantém byte a byte os três payloads aprovados:
- `app.slice MemoryLow=2G`;
- `app-graphical.slice MemoryLow=1G`;
- `app-interactive.slice MemoryLow=1G`, `CPUWeight=300`, `IOWeight=300`.

A fase continua sem classificar ou mover aplicações. Kando permanece exclusivamente no catálogo `data/app-policy.toml`, grupo `interactive`, destino `app-interactive.slice`.

## 2. Transação e compatibilidade

- A fase usa `IdentityFileTransaction` para CREATE/KEEP-only. Arquivos CREATE recebem journal por device/inode, UID, GID, mode, size e SHA-256; arquivos KEEP preexistentes não são reivindicados.
- CREATE não sobrescreve alvos. Rollback e recovery verificam identidade e link count; substituições externas e hardlinks inesperados são preservados.
- Manifesto Bash FORMAT=2 é validado estritamente, com ordem/campos/hashes/owner/mode/link count. COMMITTED permite status/dry-run e install no-op após verificar os três arquivos e o estado efetivo; não há conversão/regravação. PREPARED/inválido/divergente falha fechado e rollback legado é recusado.
- Coexistência de manifesto Bash e Python é conflito.
- Status/dry-run não criam estado privado, logs ou locks, e não fazem reload/start. Status falha se arquivos ou estado efetivo divergirem.
- Install é manual e bloqueado por lock. CREATE misto com KEEP exige que todo KEEP já esteja efetivo; all-KEEP é no-op sem manifesto.
- Rollback Python usa baseline systemd/cgroup pré-instalação. O journal marca activation_pending e permite repetir reload/start após falhas.
- Runner passa a executar o Python após fases 02 e 06; fase 08 depende do novo nome. Bash vira stub.

## 3. Testes e validação pendente

Novo `tests/test_phase07.py` cobre payloads, parser legado, metadados/links, status/dry-run sem escrita, recusa de status incompleto, preservação de KEEP, no-op de instalação legado e novo, bloqueio de rollback FORMAT=2 e CLI manual. Foram adicionados testes ao lifecycle read-only e ao registry.

A CI deve validar Python 3.12 e 3.14, `compileall`, Bash syntax e suíte integral. O coletor 009 ainda chama o Bash legado e precisa ser adaptado para invocar Python `--status`/`--dry-run` e comprovar ausência de escrita. Só então será preparado um NEXT.sh final de coleta host somente leitura. Não executar instalação, rollback nem o runner central.

Nenhum código foi executado no CachyOS durante esta etapa; nenhum drop-in, manifesto legado, systemd, cgroup ou catálogo foi alterado.

**Estado:** migração Python implementada no código, CI pendente; coletor e validação host ainda pendentes; NEXT.sh ausente.

---

**Fim do registro 051.**

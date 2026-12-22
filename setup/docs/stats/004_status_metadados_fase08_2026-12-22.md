# Status 004 — Fase 08: resultado da segunda coleta e diagnóstico dos metadados privados

**Data:** 22/12/2026  
**Branch:** `main`  
**HEAD do relatório:** `924a176d188fd37d5ca92c7f9da1a4e5d03a8157`  
**Commit pai/handoff:** `96ac3d0530132f8c6044bd7a256d39bf429a0f95`  
**Relatório:** `log/info/010_fase08_auditoria_somente_leitura_20261222T201643_332196Z.txt`  
**CI do commit do relatório:** workflow #93 (`51159540508`), jobs Python 3.12 e 3.14 PASS.

## Evidência da segunda coleta

- 61 fontes Python compiladas, sem falhas.
- 321 testes PASS no Python 3.14.10.
- Ancestry do diretório privado: PASS.
- Owner do diretório: EXPECTED.
- Modo do diretório: OTHER, portanto diferente do modo exato 0700.
- Manifesto presente.
- Gate: BLOCKED_PRIVATE_STATE.
- `sync --status` e `sync --dry-run`: NOT_RUN, não falhas dos comandos.
- Snapshot antes/depois: PASS.
- Nenhuma escrita persistente, reload/start systemd, install/rollback, Polkit ou sudo.

## Interpretação técnica

O preflight de `inspect_private_state_details()` verifica o owner e o modo do diretório e retorna imediatamente quando o modo não é 0700. Por isso, apesar de o manifesto estar presente, a coleta não classificou o tipo, owner, modo, link count ou tamanho dos arquivos manifesto/journals. Não há evidência ainda para afirmar que esses arquivos internos estejam corretos ou incorretos.

O único requisito de diretório que divergiu foi o modo; o owner corresponde ao usuário esperado. A ancestry não possui symlink, tipo inesperado ou permissões compartilhadas inseguras segundo o coletor.

## Decisão e próximo passo

Não executar `chmod` ou `chown` ainda. Antes, foi preparado o coletor 011 para verificar separadamente, somente com `lstat`, o manifesto identity-v3, o journal identity-v3 e o journal legado. Ele também repete compilação, suíte de testes e snapshot, sem abrir conteúdo, ler hashes ou alterar metadados.

O coletor 011 não executa `sync --status`, `sync --dry-run`, install, rollback, systemctl, Polkit ou sudo. A próxima coleta deve ser revisada antes de decidir se qualquer ajuste de permissões é necessário. Nenhuma instalação da fase 08 está autorizada.

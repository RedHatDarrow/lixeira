# Registro de andamento 058 — fase 08: modos de leitura sem estado persistente

**Data:** 22/12/2026  
**Branch:** `main`  
**Validação CI:** pendente

## 1. Mudança implementada

A fase 08 não cria mais `app-policy.lock` nem o diretório de estado apenas para iniciar um comando. O processo adquire um `flock` advisory diretamente no diretório já existente do catálogo:

- listagem/validação, `sync --status` e `sync --dry-run`: lock compartilhado, não bloqueante;
- mutações do catálogo, `sync --install` e `sync --rollback`: lock exclusivo, não bloqueante.

O descritor é aberto como diretório com `O_DIRECTORY` e `O_NOFOLLOW`. O lock é liberado e o descritor fechado no `finally`; não há arquivo de lock nem alteração de metadados do diretório por chmod/mkdir.

## 2. Estado privado da sincronização

`sync_catalogue()` agora cria `state_dir` somente no modo `install`. Status e dry-run validam eventual caminho de estado preexistente, mas se ele estiver ausente continuam sem criá-lo. `sync --rollback` também retorna sem estado quando o diretório não existe; não cria diretório para reportar que não há transação.

Os comandos de escrita de catálogo continuam podendo criar backups no estado privado quando existe um catálogo anterior. Symlinks e tipos incorretos no diretório de estado são recusados antes da escrita do backup.

## 3. Testes adicionados

Quatro testes de regressão verificam:
- `sync --dry-run` não cria estado nem lock file;
- `sync --status` não cria estado nem lock file;
- `validate` do catálogo não cria estado nem lock file;
- lock compartilhado impede lock exclusivo concorrente e não cria arquivo persistente.

Todos os testes usam o catálogo versionado e diretórios systemd/estado temporários. Nenhuma unidade, drop-in, TOML, manifesto real, systemd ou cgroup é alterado.

## 4. Limitações mantidas

Esta mudança resolve somente criação de diretório/arquivo de lock nos modos de leitura e coordenação entre invocações que usam o mesmo caminho de catálogo. Ela **não** torna o acesso a todos os arquivos fd-relative/no-follow, nem corrige TOCTOU, nem torna o journal/rollback atual identity-safe. O manifesto ainda guarda conteúdo e hashes; a substituição externa por inode diferente com conteúdo idêntico continua sendo uma lacuna.

Não executar `sync --install`, `sync --rollback` ou o runner central para validar esta refatoração. A próxima etapa segue sendo o projeto e os testes de uma transação CREATE/KEEP/UPDATE/REMOVE com identidade dos objetos e recuperação.

**Estado:** implementação de leitura sem estado persistente adicionada; quatro testes novos; CI pendente; nenhuma operação no host executada.

---

**Fim do registro 058.**

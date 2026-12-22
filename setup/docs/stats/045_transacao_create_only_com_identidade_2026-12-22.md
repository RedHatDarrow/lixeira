# Registro de andamento 045 — fundação transacional CREATE-only com identidade

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `06300cc13fb9ff1ad53e08c20862b13e3d7704bd`

## 1. Objetivo

Criar uma primitiva compartilhada para a migração da fase 07: operações CREATE/KEEP-only cujo rollback prova a identidade do objeto. A transação existente `FileTransaction` compara conteúdo e metadados, mas não registra a identidade do inode do arquivo final; não é suficiente isoladamente para remover com segurança um arquivo que tenha sido substituído por outro com bytes idênticos.

## 2. Implementação

Novo módulo `src/setup_core/identity_transaction.py`:
- `ObjectIdentity` captura device, inode, UID, GID, mode, size e SHA-256, com leitura limitada, `O_NOFOLLOW`, comparação de `fstat/lstat` e validação de estabilidade durante a leitura.
- `IdentityFileTransaction` aceita apenas destinos ausentes (CREATE) ou arquivos exatos preexistentes (KEEP); divergências, symlinks, tipos errados e destinos fora das raízes autorizadas falham fechados.
- CREATE usa arquivo stage no mesmo diretório e hard-link no-replace. O journal PREPARED recebe a identidade do stage antes de criar o caminho final.
- O journal registra identidades de arquivos e diretórios gerenciados. Rollback valida os objetos antes de removê-los e preserva substituições externas.
- KEEP preexistente nunca entra como objeto reivindicado no journal; é registrado separadamente apenas para verificar a política enquanto a transação existir.
- Status e dry-run dessa primitiva consultam o journal e o filesystem, mas não criam logs, locks ou diretórios.

A primitiva ainda não está conectada à fase 07. A compatibilidade com o manifesto Bash FORMAT=2 será implementada no componente, com leitura estrita e rollback legado bloqueado.

## 3. Testes

Novo `tests/test_identity_transaction.py` contém oito cenários: dry-run/status sem escrita, CREATE/COMMITTED/rollback, KEEP preexistente, substituição externa de bytes idênticos, recuperação PREPARED por inode registrado, objeto PREPARED sem identidade preservado, symlink e destino fora da raiz.

A CI desta etapa ainda está pendente. Nenhuma operação no host, alteração de política, drop-in, manifesto legado, systemd ou cgroup foi realizada. `NEXT.sh` permanece ausente, pois esta etapa não solicita execução no host.

**Estado:** fundação de transação por identidade implementada; testes adicionados; CI pendente; integração na fase 07 pendente.

---

**Fim do registro 045.**

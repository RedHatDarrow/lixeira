# Registro de andamento 062 — primitivas dirfd e renameat2 para a fase 08

**Data:** 22/12/2026  
**Branch:** `main`  
**Base:** `4edae016c6953157049d033869ca779dbee1e80d`  
**Validação CI:** pendente

## 1. Implementação de baixo nível

Foi criado `src/setup_core/identity_mutation.py` com primitivas Linux independentes de qualquer instalador:
- `DirectoryChain` abre a cadeia completa de diretórios por descritor, componente a componente, sem seguir symlinks, retém os FDs e permite revalidar as identidades das entradas;
- `MutationObjectIdentity` e `capture_object_at()` registram device/inode, UID/GID, modo, tamanho e SHA-256 de um arquivo regular, verificando estabilidade por fstat/stat e link count;
- `create_staged_file_at()` cria e sincroniza um arquivo temporário por dirfd;
- `link_no_replace_at()` promove um segundo nome para o mesmo inode sem substituir destino existente;
- `rename_exchange_at()` e `rename_no_replace_at()` expõem `renameat2` com flags fixas, recusando fallback inseguro se a função não existir;
- nomes são validados como basename, rejeitando caminhos e traversal.

As primitivas são fd-relative e não chamam caminhos absolutos para abrir os arquivos finais depois de abrir o diretório. O módulo não implementa ainda journal, plano de operação ou recuperação transacional.

## 2. Testes isolados

Nova suíte `tests/test_identity_mutation.py` adiciona **14 testes** para:
- captura e round-trip de identidade;
- substituição por inode diferente mesmo quando bytes são iguais;
- rejeição de symlinks, ancestrais symlinkados e hardlinks inesperados;
- detecção de diretório substituído depois de aberto;
- criação/fsync de stage com modo esperado;
- link no-replace e colisão preservando ambos os objetos;
- exchange atômico e rename no-replace;
- rejeição de nomes com traversal.

Tudo usa diretórios temporários. A classe ainda não é usada por `08_app_policy.py`, e nenhuma transação, instalação, rollback, TOML de produção ou configuração do host foi executada.

## 3. Limites e próximo passo

Estas são building blocks, não a implementação da transação. Ainda faltam:
- journal PREPARED/COMMITTED com identidades before/after e referências de backup;
- aplicação ordenada CREATE/KEEP/UPDATE/REMOVE e classificação explícita KEEP;
- rollback/recovery crash-safe, cleanup de backup e activation_pending;
- manejo das transações/formato legado da fase 08;
- testes de falha em cada ponto entre promoção, reload, commit e rollback.

A matriz CI Python 3.12/3.14 deve aprovar esta camada antes da construção da transação. Não executar `sync --install` ou `sync --rollback` para validar.

**Estado:** primitivas dirfd/renameat2 e 14 testes adicionados; CI pendente; fase 08 ainda não integrada; nenhum comando no host executado.

---

**Fim do registro 062.**

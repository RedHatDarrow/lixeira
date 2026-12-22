# Registro de andamento 067 — ciclo de vida identity-safe dos diretórios da fase 08

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `829e08ed69e197dfb8b9351ef50a19b098c2c206`  
**Status:** implementação adicionada; 47 testes locais; CI desta revisão pendente; fase 08 não integrada

## 1. Journal v2 e planejamento de diretórios

O núcleo `IdentityMutationTransaction` foi ampliado para o formato `identity-mutation-v2` / schema 2. O journal agora registra a tabela `directories` além das operações de arquivo. Cada entrada contém caminho final, diretório-pai, identidade do pai, identidade do diretório criado e nome de stage oculto.

O planner percorre os componentes do caminho desde a raiz permitida com dirfds, `O_DIRECTORY | O_NOFOLLOW`, `lstat` e comparação com `fstat`. Diretórios existentes são apenas verificados e nunca reivindicados. Componentes ausentes só são planejados para operações CREATE; KEEP/UPDATE/REMOVE continuam exigindo diretório-pai já existente.

## 2. Criação e promoção

Cada diretório ausente é criado primeiro por um nome temporário aleatório `.identity-dir-<128-bit-hex>` no próprio diretório-pai. O stage é aberto sem seguir symlinks, comparado com a entrada observada, fixado em modo 0755 e sincronizado. A identidade device/inode/owner/mode é persistida no journal enquanto o descritor ainda está aberto. Só então o nome temporário é promovido ao destino com `renameat2(RENAME_NOREPLACE)`; a entrada final é novamente comparada com o descritor retido.

Depois da criação ordenada pai→filho, a identidade de cada diretório-pai de alvo é ligada à operação CREATE e persistida antes da criação/promoção dos arquivos.

## 3. Rollback e recuperação

O rollback percorre os arquivos em ordem inversa e depois os diretórios em ordem inversa (filho→pai). Um diretório final ou stage só é removido por `rmdir` quando sua identidade registrada corresponde exatamente ao descritor aberto e a pasta está vazia. Diretórios preexistentes nunca são removidos.

Se houver crash depois de criar um stage mas antes de persistir sua identidade, o objeto desconhecido é preservado e o journal fica `rollback_failed`. Se a identidade já foi persistida, recovery pode reconhecer e remover o stage ou o nome final, conforme o ponto da promoção. Substituições, symlinks, caminhos ocupados por objetos desconhecidos e diretórios que contenham arquivos externos são preservados. As pós-condições dos diretórios são verificadas antes e depois dos callbacks de ativação/validação, antes de COMMITTED.

## 4. Testes e evidências

A suíte `tests/test_identity_mutation_transaction.py` foi ampliada para **47 testes**. Os novos casos cobrem dry-run sem escrita, criação multinível e deduplicada, preservação dos diretórios existentes, recusa de pais não diretórios, restrição CREATE, corridas na promoção, interrupções antes/depois da persistência da identidade, recovery, substituição de diretórios e conteúdo externo impedindo rmdir.

A compilação sintática e **47/47 testes locais passaram** no harness temporário já usado pelo desenvolvimento, que fornece uma implementação substituta da interface low-level. Esse resultado é preliminar. A CI com o módulo real `setup_core/identity_mutation.py` é o gate de aceitação e está pendente neste registro.

## 5. Limites e continuidade

- O formato de journal foi avançado de v1 para v2; formato desconhecido/antigo é recusado, sem migração automática.
- A rotação/handoff de gerações, a limpeza de backups antigos somente após novo commit completo e o bloqueio de uma segunda geração ainda precisam ser tratados.
- Não há integração com `08_app_policy.py`, interpretação do manifesto/transação legado, coletor host ou validação live.
- O catálogo TOML, runner, políticas aplicadas e sistema do usuário não foram alterados. Não executar `sync --install` nem `sync --rollback`.

**Estado:** ciclo de vida fd-relative dos diretórios-pai adicionado; 47 testes locais PASS; CI pendente; rotação de journal/backups e integração fase08 pendentes; nenhuma ação no host executada.

---

**Fim do registro 067.**

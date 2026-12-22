# Registro de andamento 061 — decisão de arquitetura da transação identity-safe da fase 08

**Data:** 22/12/2026  
**Branch:** `main`  
**Base:** `fa91986fd9bc77b24eeaf93124d927a14a9eab79`  
**Status:** decisão de projeto; implementação pendente

## 1. Comparação das primitivas existentes

A revisão de `setup_core` confirmou que nenhuma classe atual satisfaz isoladamente a fase 08:

- `FileTransaction` permite CREATE/KEEP/UPDATE/REMOVE e recuperação por snapshots de conteúdo/metadados, mas não vincula os objetos gerenciados a device/inode. Uma substituição externa por outro inode com bytes idênticos pode ser confundida com o objeto esperado.
- `IdentityFileTransaction` valida device/inode, UID/GID, modo, tamanho, hash e link count, usa no-follow e preserva substituições, mas é restrita a CREATE/KEEP. Não implementa UPDATE/REMOVE nem preserva o objeto anterior para rollback.
- `FileLock` cria diretório e arquivo persistente. A fase 08 já deixou de usá-lo para leituras: o commit 07b98fc usa flock advisory no diretório existente do catálogo.

Não ampliar `FileTransaction` em lugar de todos os outros chamadores nem alterar o contrato CREATE/KEEP da primitiva existente. A decisão é introduzir uma terceira abstração explícita para mutações por identidade.

## 2. Abstração proposta

Criar `setup_core/identity_mutation.py`, com `IdentityMutationTransaction`, para operações CREATE/KEEP/UPDATE/REMOVE.

Cada objeto será descrito por identidade capturada com descritor aberto e verificação fstat antes/depois:
- device e inode;
- UID, GID e modo;
- tamanho e SHA-256;
- tipo regular e link count esperado.

Todas as operações sobre alvos devem usar descritores de diretório e caminhos relativos a dirfd. Cada componente da hierarquia será aberto com `O_DIRECTORY | O_NOFOLLOW`; comparar a entrada lstat no diretório pai com o fstat do descritor aberto. Não separar um teste de symlink de uma operação posterior por caminho absoluto.

## 3. Promoção e preservação dos objetos

Os arquivos temporários ficam no mesmo diretório do destino, em nomes ocultos e sem sufixo `.conf`, para garantir mesma filesystem e evitar leitura como drop-in.

- **CREATE:** construir e validar o arquivo temporário; promover para o destino por hard link no-replace; verificar identidade e link count; retirar o nome temporário somente depois da verificação.
- **KEEP:** aceitar apenas um objeto já gerenciado e com identidade/conteúdo exatos. Não adotar automaticamente um arquivo desconhecido apenas porque tem bytes iguais.
- **UPDATE:** construir e validar o novo objeto no mesmo diretório e executar `renameat2(RENAME_EXCHANGE)` com o destino. Depois da troca, o nome temporário deve identificar exatamente o objeto anterior; conservá-lo como backup do último sync.
- **REMOVE:** mover o destino para um backup oculto por `renameat2(RENAME_NOREPLACE)`, confirmar que o objeto movido tem a identidade esperada e manter o backup até o rollback deixar de ser possível.

A promoção de UPDATE falha fechada se `renameat2(RENAME_EXCHANGE)` não estiver disponível. Não usar `os.replace` como fallback, pois perderia a verificação atômica de qual objeto foi substituído.

## 4. Journal, crash recovery e rollback

Um novo formato versionado de journal precisa ser separado do formato atual. Antes do primeiro efeito, persistir e fsync um estado PREPARED com operação, identidade before/after prevista, nomes de stage/backup, diretórios afetados e manifesto anterior. As identidades observadas depois de cada promoção são persistidas antes da próxima operação.

A recuperação não confia apenas em um campo de progresso: compara as identidades reais nos caminhos destino/stage/backup e classifica se cada etapa não começou, foi promovida ou divergiu. Estados impossíveis, arquivos com hardlink inesperado ou qualquer identidade não reconhecida são preservados e produzem recovery_failed, sem apagar ou sobrescrever o objeto.

Rollback:
- CREATE: retirar o destino por rename no-replace para quarentena, verificar identidade do objeto movido e só então removê-lo; se for outro objeto, tentar restaurá-lo ao nome original sem sobrescrever um destino que reapareceu.
- UPDATE: trocar destino e backup por exchange somente quando ambos correspondem às identidades after/before registradas; verificar os dois lados e preservar qualquer substituição inesperada.
- REMOVE: restaurar backup com rename no-replace apenas quando o destino estiver ausente.
- KEEP: confirmar que a identidade continua igual.

O journal deve reter backups do último sync até o rollback ou até um sync subsequente ter sido completamente validado e confirmado. Limpar backups de transações anteriores só depois do commit do novo sync. Falha em reload/validação precisa persistir activation_pending e permitir repetição idempotente da ativação.

## 5. Compatibilidade do formato atual e limites

O manifesto/transação atuais da fase 08 guardam conteúdo, hashes e snapshots, mas não identidade de objeto. A migração não deve convertê-los nem reivindicar retrospectivamente seus inodes. A regra proposta para a implementação:
- status/dry-run podem reconhecer formato antigo em leitura, informando explicitamente que não oferece rollback por identidade;
- rollback de transação antiga sem identidade é recusado;
- install sobre estado antigo só pode ser um no-op depois de validar que manifesto, catálogo, arquivos e estado efetivo já correspondem exatamente. Qualquer UPDATE/REMOVE necessário deve falhar fechado e pedir migração/revisão manual, sem sobrescrever arquivos legados.

A ausência observada do drop-in legado Kando não é autorização para criá-lo. O catálogo TOML não mudou.

## 6. Validação necessária antes de qualquer coleta no host

A suíte isolada deve cobrir:
- os quatro tipos de operação e KEEP sem adoção;
- rollback de CREATE/UPDATE/REMOVE;
- substituição externa por inode distinto com conteúdo idêntico;
- symlink no destino, em cada ancestral e no caminho de state/journal;
- hardlinks inesperados, arquivos especiais, owner/mode divergente;
- concorrência e no-replace;
- interrupção depois de PREPARED, depois de cada promoção, antes/depois de reload, antes/depois de COMMITTED e durante rollback;
- ativação pendente/retry;
- compatibilidade estrita com manifesto legado e recusa do rollback antigo;
- snapshots de status/dry-run sem escrita persistente.

A validação local desta decisão verificou que o ambiente Linux de desenvolvimento disponibiliza `libc.renameat2`, que `RENAME_EXCHANGE` troca dois arquivos atomicamente e que `RENAME_NOREPLACE` retorna EEXIST e preserva o destino existente. Isso é apenas um teste das primitivas no ambiente de desenvolvimento, não uma validação no CachyOS nem da transação completa.

**Estado:** arquitetura documentada; ainda não implementada; não executar `sync --install` ou `sync --rollback` para testar. A implementação deve ser feita em commits menores, com testes isolados antes de preparar qualquer coletor host.

---

**Fim do registro 061.**

# Registro de andamento 066 — primeiro núcleo da transação identity mutation da fase 08

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `7211b6a1638542f8639e72994d6448c54cab238d`  
**Status:** núcleo file-level implementado; CI pendente; integração com a fase 08 não iniciada

## 1. Implementação

Foi adicionado `src/setup_core/identity_mutation_transaction.py`, sem alterar os contratos de `FileTransaction` ou `IdentityFileTransaction`.

A nova camada apresenta `IdentityMutationRequest` e `IdentityMutationTransaction`, com operações explícitas:

- **CREATE:** grava stage privado no diretório do alvo, persiste sua identidade e promove por hard link no-replace.
- **KEEP:** exige a identidade já capturada do objeto existente; não adota arquivos apenas por igualdade de conteúdo.
- **UPDATE:** troca stage e alvo por `renameat2(RENAME_EXCHANGE)`, preservando o objeto anterior como backup.
- **REMOVE:** move o objeto esperado para nome de backup por `renameat2(RENAME_NOREPLACE)`.

O journal `identity-mutation-v1` é privado, versionado, validado por schema, sincronizado com fsync e atualizado por promoção identity-safe. O diretório do journal deve existir, pertencer ao usuário e ser privado/gravável. A coordenação usa flock advisory no descritor do diretório já existente; não cria lockfile persistente.

As operações de alvo usam `DirectoryChain` e dirfds. O journal registra identidade do diretório-pai de cada alvo e recusa recuperação se a cadeia ou a identidade do diretório tiver mudado. As rotinas de rollback/recovery classificam CREATE/UPDATE/REMOVE pelas identidades encontradas nos nomes de destino, stage e backup; substituições externas, hardlinks inesperados e objetos não reconhecidos são preservados com `rollback_failed`.

O núcleo oferece `dry_run()`, `status()`, `apply()`, `rollback()` e `recover()`. Ativação e validação são callbacks, com `activation_pending` persistido antes da chamada externa para permitir retry após interrupção.

## 2. Testes e evidências

Foi adicionada `tests/test_identity_mutation_transaction.py` com **34 testes isolados**, cobrindo:
- CREATE/KEEP/UPDATE/REMOVE, operações combinadas, retenção de backup e rollback;
- recuperação após interrupções simuladas nas fronteiras de stage, promoção, exchange, rename e ativação;
- substituições externas por novo inode, inclusive com bytes idênticos;
- colisão de CREATE, corridas em UPDATE/REMOVE e hardlinks inesperados;
- cadeia de diretórios substituída, symlinks, traversal, journal path e diretório privado;
- flock concorrente, dry-run sem escrita e verificação após callback de validação.

A compilação sintática e os **34 testes locais passaram** no harness temporário de desenvolvimento. Esse harness forneceu uma implementação substituta da interface das primitivas de baixo nível; portanto, este resultado local **não substitui a CI** com o módulo real `setup_core/identity_mutation.py`. A validação CI do novo núcleo permanece pendente neste registro.

## 3. Limites deliberados desta etapa

- Todos os diretórios-pai dos alvos precisam existir. A classe ainda não cria, registra ou remove diretórios gerenciados; a integração da fase 08 exigirá esse ciclo de vida.
- Há um único journal ativo por caminho. Um journal COMMITTED bloqueia outro `apply()` até que a transação seja revertida; não existe ainda rotação entre gerações nem limpeza de backups somente após a próxima sincronização ser confirmada.
- Um stage criado antes de sua identidade ser persistida é desconhecido e não é removido por adivinhação: a recuperação preserva o objeto e retém `rollback_failed`.
- O manifesto/transaction legado da fase 08 ainda não é reconhecido nem integrado a esta classe. Não há conversão, adoção ou rollback legado.
- `08_app_policy.py`, o catálogo TOML, o runner e o sistema do usuário não foram alterados ou executados. Não usar esta classe na sincronização real nem executar `sync --install`/`sync --rollback` nesta etapa.

## 4. Continuidade

1. Obter aprovação CI com Python 3.12/3.14 e as primitivas reais.
2. Implementar gerenciamento identity-safe dos diretórios-pai necessários à árvore de drop-ins.
3. Implementar handoff/rotação de gerações do journal e retenção/limpeza de backups no limite correto de commit.
4. Ampliar testes de crash/recovery, metadados, schema e concorrência conforme os critérios de stats/061.
5. Só então integrar o núcleo em `08_app_policy.py`, mantendo a compatibilidade legada estrita e o CLI existente.
6. Depois da integração e CI, preparar coleta host sanitizada somente para `sync --status` e `sync --dry-run`; nenhuma instalação ou reversão.

**Estado:** primeiro núcleo file-level e 34 testes adicionados; execução local de desenvolvimento PASS com harness substituto; CI pendente; diretórios, rotação de journal, integração phase08 e validação host ainda pendentes; nenhuma operação no host executada.

---

**Fim do registro 066.**

# Registro de andamento 048 — correção da captura KEEP na transação por identidade

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `1bddad853bf1ddd0313ca44a400e935420aa16fa`  
**CI que identificou a falha:** workflow `50954444179`

## 1. Resultado CI

A primeira CI da validação estrita do journal falhou em Python 3.12 e 3.14 no teste `test_exact_preexisting_file_is_keep_and_never_claimed`. O rastreamento identificou uma referência residual a `FileSnapshot` na construção do registro KEEP, após a migração da captura limitada para `ObjectIdentity`.

## 2. Correção

A construção dos registros KEEP agora usa `ObjectIdentity.capture(path)`, consistente com o helper `_keep_record` e com a verificação limitada por tamanho, modo, proprietário, grupo, hash e inode. A política de CREATE/KEEP e os arquivos preexistentes permanecem inalterados.

A CI da correção está pendente. Nenhuma instalação, rollback ou operação no host ocorreu.

**Estado:** referência residual corrigida; matriz CI pendente.

---

**Fim do registro 048.**

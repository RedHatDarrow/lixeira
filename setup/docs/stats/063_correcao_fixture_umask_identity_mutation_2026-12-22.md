# Registro de andamento 063 — correção do fixture de modo sob umask restritivo

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `f8b608ee42d1c63131eba53dfc61562f556d532a`  
**CI inicial:** `50974173750` — falha nos dois ambientes

## 1. Resultado da primeira CI das primitivas

A matriz compilou os módulos e executou **246 testes** em Python 3.12 e 3.14. Treze dos 14 novos testes da transação identity-safe passaram. O teste `test_capture_records_inode_metadata_and_content` falhou ao esperar modo `0644`, pois o workflow executa a suíte com `umask 077`; o fixture criado com `Path.write_bytes()` ficou com modo `0600`.

Não foi uma falha da captura de identidade ou do módulo de produção. A suíte já tinha cobertura explícita para modos fornecidos a `create_staged_file_at()` (que usa `fchmod`).

## 2. Correção

O fixture agora aplica `target.chmod(0o644)` depois de escrever o arquivo. O teste passa a validar modo conhecido independentemente do umask, sem afrouxar o workflow restritivo e sem alterar produção.

## 3. Próxima validação

Repetir CI Python 3.12/3.14, compileall e a suíte completa. A implementação das primitivas somente será considerada validada depois de ambos os jobs passarem.

**Estado:** fixture corrigido; CI de confirmação pendente; nenhuma operação no host executada.

---

**Fim do registro 063.**

# Registro de andamento 050 — inferência de ativação na transação por identidade

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `e00b816525af5e28dc3aae9e0fc073366530852d`  
**CI que identificou a falha:** workflow `50954887889`

## 1. Resultado CI

A CI do registro 049 falhou nos dois ambientes apenas no teste existente que garante ativação de rollback após uma validação falhar. O novo campo `activation_required` tinha sido inicializado somente quando declarado nos metadados, mas o chamador já havia fornecido callback de ativação.

## 2. Correção

Ao criar o journal, a transação agora infere `activation_required=true` quando recebe `activate` ou `rollback_activate`, salvo substituição explícita por metadado. Assim, o comportamento anterior dos chamadores com callbacks é preservado e a recuperação por `activation_pending` funciona após falha do callback. Componentes sem callbacks permanecem sem obrigação de ativação.

CI de confirmação pendente. Nenhuma configuração host ou implementação de fase foi alterada.

**Estado:** inferência do metadado adicionada; CI pendente.

---

**Fim do registro 050.**

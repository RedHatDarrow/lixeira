# Restauração do snapshot do scope escapado

**Data:** 30/12/2026. **Branch:** `main`. **Base:** commit `0f19de0f48929054df7a86daf8e29a0c33267180`.

## Revisão de diff

Após corrigir o `SyntaxError` da CI #329, a inspeção do diff encontrou uma remoção indevida: `escaped_snapshot` tinha sido classificada incorretamente como variável não utilizada, embora ainda fosse passada a `create_scope_preservation_guards()`. Sem a atribuição, a prova falharia ao iniciar a etapa do guard do scope de controle.

## Correção

A declaração do dicionário e sua atribuição com o snapshot controlado `(active, app.slice, avoid)` foram restauradas. Isso garante que o guard exato mantenha as propriedades originais do scope criado pelo próprio teste. A validação separada dos caminhos genérico e específico, da identidade device/inode e dos valores efetivos continua obrigatória.

## Estado

A falha foi identificada por revisão de código antes de publicar o `NEXT.sh` e antes de qualquer execução host. Nenhuma política de produção, catálogo, drop-in OOMD ou aplicativo real foi alterado. A CI da árvore corrigida ainda precisa aprovar em Python 3.12 e 3.14.

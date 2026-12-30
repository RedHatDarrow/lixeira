# 055 — Preservação de scopes ativos durante a prova genérica app-.scope

**Data:** 30/12/2026 (America/Sao_Paulo)  
**Base:** `main`, commit `cdd272c9d0e86ae72fbc8927c686dcbcf0873af7`.  
**Tipo:** revisão da prova temporária; nenhuma política persistente ou catálogo foi alterado.

## Motivação

As tentativas anteriores do relatório 028 foram bloqueadas por `EXISTING_APP_SCOPE_WOULD_CHANGE`: scopes app-* ativos estavam fora de `app-graphical.slice`/OOM `none` e não tinham uma regra específica que garantisse sua preservação durante o reload de teste. Fechar serviços persistentes ou afrouxar o gate não era apropriado.

## Alteração preparada

A prova 002 deixa de rejeitar apenas por diferença de política. Ela captura a lista de scopes app-* ativos e, para cada unidade cujo estado atual difere do padrão `graphical/none`, cria um drop-in temporário na pasta exata dessa unidade, fixando a `Slice` e `ManagedOOMPreference` efetivas. O arquivo usa nome de alta precedência, é criado sem sobrescrita, e seus device/inode ficam em memória para limpeza segura. A prova exige que o drop-in exato apareça em `DropInPaths` após a recarga e desapareça após a limpeza.

A identidade e as propriedades são revalidadas antes do daemon-reload, depois do reload e após a limpeza. O limite é de 64 scopes. Nomes/slices/OOM inválidos, mudança de identidade ou propriedades, diretório inseguro, colisão ou alteração do snapshot bloqueiam/fazem falhar o procedimento. Se a limpeza de scopes de teste falhar, os drop-ins não são removidos.

O relatório 028 ganha `existing_app_scopes_protected`, `existing_app_scope_guards_loaded`, `existing_app_scope_guards_removed` e `existing_app_scope_guard_count`, este último somente numérico. Nenhuma identidade dinâmica, valor de política ou caminho é persistido. O OOMD drop-in da fase 06 em `app-.scope.d` continua protegido e fora da limpeza.

## Limites

- A prova ainda cria somente os dois drop-ins funcionais temporários e três scopes sleep controlados, além dos guards exatos necessários para preservar unidades ativas.
- Não encerra, reinicia, move ou altera diretamente aplicativos reais.
- Não altera `app-policy.toml`, catálogo, manifesto, configuração persistente ou runtime properties.
- `NEXT.sh` anterior, que instalava apenas o mapeamento específico AppManager, é removido nesta etapa.
- A regra genérica produtiva `app-.scope.d` continua inativa. Somente um relatório 028 integralmente PASS autoriza a etapa seguinte de implementação.

## Validação

Testes de regressão cobrem snapshot sem bloqueio por política não padrão, guard exato com os valores atuais, verificação de DropInPaths, ausência de guard para scopes já em graphical/none, recusa de propriedades alteradas/inseguras e sanitização da contagem. A CI desta revisão ainda está pendente; o novo NEXT.sh será publicado em commit isolado somente após CI aprovada.

## Próximo passo

Após a CI, publicar NEXT.sh isolado para executar somente a prova 002 como usuário normal, sem sudo. O usuário envia apenas o novo relatório `028_validar_dropin_generico_app_scope_<timestamp>.txt`. Não realizar commits enquanto aguarda o resultado host.

# Registro de andamento 068 — rotação segura da geração de journal identity mutation

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `d5113e7f8565e2c8f4308a888845004aec4713b4`  
**Status:** implementação de gerações adicionada; 53 testes na suíte; CI pendente; fase 08 não integrada

## 1. CI da etapa anterior

O commit `d5113e7f8565e2c8f4308a888845004aec4713b4` passou no workflow `50989733333`:
- Python 3.12: job completo PASS;
- Python 3.14: job completo PASS;
- `compileall`, sintaxe Bash e suíte completa sob umask restritivo: PASS nos dois ambientes.

A aprovação encerra a validação CI do ciclo de vida de diretórios de stats/067. O registro 067 permanece histórico e não foi reescrito.

## 2. Handoff entre gerações

O journal foi avançado para `identity-mutation-v3` / schema 3. Cada geração tem `generation_id`; uma geração nova registra temporariamente `previous_generation`, que contém a última geração COMMITTED anterior. A substituição do journal para PREPARED é atômica e ocorre antes dos efeitos. Os backups antigos permanecem intocados durante todo o preparo e aplicação da geração nova.

Comportamento de recuperação:
- Se a geração nova não chega a COMMITTED, rollback/recovery reverte seus efeitos e restaura como journal ativo a geração anterior, incluindo seus backups.
- Após COMMITTED da geração nova, inicia-se a limpeza dos backups UPDATE/REMOVE da geração anterior, sempre verificando a identidade device/inode/conteúdo registrada.
- A ausência de um backup anterior é tratada como resultado idempotente de limpeza interrompida. Um nome ocupado por inode/conteúdo diferente causa falha fechada, preserva o objeto e mantém `previous_generation` pendente no journal COMMITTED atual.
- `recover()` repete a limpeza de forma idempotente. `apply()` e `rollback()` não avançam enquanto a limpeza anterior não puder ser concluída.
- Depois da limpeza, o campo anterior é removido; a geração atual mantém seus próprios backups para permitir o rollback do último sync.
- `dry_run()` aceita o journal COMMITTED atual quando não há limpeza pendente, sem escrever estado.

A retenção intencional é de uma geração reversível: após uma nova geração COMMITTED e limpeza concluída, é possível reverter para o estado de arquivos imediatamente anterior, mas não continuar retrocedendo por todas as gerações históricas. Uma geração interrompida antes de COMMITTED restaura o journal anterior e preserva seu rollback.

Diretórios criados por gerações supersedidas não são removidos durante a limpeza de backups, pois podem continuar sendo usados pela geração atual. O rollback da geração ativa continua removendo apenas os diretórios que ela própria criou e cuja identidade permaneça exata e vazia. Diretórios antigos eventualmente vazios podem permanecer no sistema; a limpeza conservadora evita apagar estruturas em uso.

## 3. Testes

A suíte `tests/test_identity_mutation_transaction.py` agora contém **53 testes**. Seis casos novos cobrem:
- três gerações sequenciais, limpeza apenas dos backups supersedidos e rollback da geração mais recente;
- falha na nova geração restaurando o journal COMMITTED anterior;
- crash após exchange recuperado para a geração anterior;
- crash durante limpeza dos backups e retry via `recover()`;
- recusa de backup substituído por outro inode com bytes idênticos;
- dry-run somente leitura com geração COMMITTED ativa.

A CI desta versão v3 ainda precisa aprovar os dois ambientes Python 3.12/3.14, com as primitivas reais.

## 4. Limites e próxima etapa

- O schema v1/v2 não é convertido automaticamente. Não existia integração da classe com fase 08 nem journal de produção criado por ela; portanto, não há migração de host.
- Handoff mantém somente a geração atual reversível. O backup anterior só é descartado depois de a nova geração estar COMMITTED.
- Se um backup supersedido tiver identidade inesperada, o journal atual permanece COMMITTED com limpeza pendente e as operações seguintes são bloqueadas; o objeto desconhecido nunca é apagado.
- Não há integração com `08_app_policy.py`, compatibilidade com o manifesto/transação legado, coletor host ou validação live. Catálogo TOML, runner, políticas do host e systemd não foram alterados.
- Não executar `sync --install` ou `sync --rollback` para testar.

**Estado:** CI do ciclo de diretórios aprovada; journal v3 com handoff de geração e cleanup identity-safe implementado; suíte ampliada para 53 testes; CI v3 pendente; integração fase08 e validação host não iniciadas.

---

**Fim do registro 068.**

# 042 — CI aprovada e preparação do handoff read-only de scopes

**Data:** 29/12/2026 (America/Sao_Paulo)  
**Base:** `main`, `a76f8859bebc752ec861c18fc64618d9e64994ed`.  
**Implementação:** `79dd7d8237f587adfdd0e15b4e87f75f3ad4d764`; correção de fixture: `28bccbd1a19b28c31f68d480d8eec6a2aace59e7`.

## CI

A primeira execução (#289, `52633990685`) encontrou uma única falha no teste de relatório: a fixture usava `tmux-spawn-*.scope`, fora do prefixo `app-`, enquanto a asserção verificava o contador de scopes app-*. A implementação e a compilação passaram; a causa foi somente inconsistência entre fixture e expectativa.

A fixture foi corrigida para representar um scope `app-*` desconhecido. A CI #290 (`52634276204`) concluiu com sucesso:
- Python 3.12: **561 testes aprovados**.
- Python 3.14: **561 testes aprovados**.
- `compileall`: PASS.
- sintaxe dos scripts Bash e validação do entrypoint: PASS.

A CI #291 (`52634523748`) também aprovou a sincronização documental nos dois runtimes, com 561 testes em cada versão, compilação e verificações Bash.

## Handoff host

O antigo `NEXT.sh` chamava a prova temporária mutável `002_validar_dropin_app_scope.py`. Foi removido neste commit de preparação para evitar executar por engano essa prova enquanto a investigação das políticas efetivas dos scopes desconhecidos ainda está em andamento.

O próximo `NEXT.sh` será publicado em commit isolado e chamará exclusivamente o coletor read-only `023_auditar_scopes_process_cgroups_readonly.py`. Não exige fechar AppManager, o daemon de atualização AppImage ou quaisquer aplicativos/serviços persistentes. O terminal local mostrará unidade, Slice efetiva validada, ManagedOOMPreference e rótulos comm sanitizados; o relatório 027 manterá apenas buckets fixos e contagens.

O coletor não altera processos, unidades, cgroups, propriedades, drop-ins, catálogo, controladores ou políticas; não executa `daemon-reload`, sudo ou Polkit. Após o NEXT final, não haverá commits adicionais até receber e analisar o relatório host.


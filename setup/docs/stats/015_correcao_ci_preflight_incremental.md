# 015 — Correção da CI do preflight incremental Ghostty

**Base:** commit `5c232239ab1a768941c5620b876790bd9d90d17f`  
**CI:** workflow `Validate setup project`, run `52420915808`  
**Resultado inicial:** 513 testes em Python 3.12 e 513 em Python 3.14; uma falha igual nas duas versões.

## Causa

A falha foi isolada em `test_info_collector_014.Phase09ScopeCataloguePreflightTests.test_report_contains_only_aggregates_and_fixed_classifications`. A chamada de `render_report` no teste ainda fornecia `CREATE=4/KEEP=9`, o plano histórico da instalação inicial, enquanto a asserção já esperava o plano incremental `CREATE=1/KEEP=13/UPDATE=1/REMOVE=0`.

O coletor 014 também preservava duas frases de interpretação com o plano inicial e com a afirmação antiga de que não havia regra Ghostty. Nenhum outro teste falhou; as duas versões apresentaram exatamente a mesma falha.

## Correção

A fixture agora entrega as contagens incrementais esperadas. As interpretações do relatório 014 foram atualizadas para explicar que o CREATE é o drop-in Ghostty novo, os treze KEEP preservam os drop-ins existentes e o UPDATE registra a nova geração do manifesto identity-v3. O texto também deixa claro que Firefox permanece sem padrão, enquanto o prefixo Ghostty já foi comprovado.

A correção não altera o catálogo, o matcher, o gate/instalador, a configuração do host ou unidades systemd. A aprovação da nova CI ainda é requisito para publicar o NEXT.sh de instalação.

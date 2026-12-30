# 071 — Implementação genérica de app-*.scope após prova host aprovada

**Data:** 30/12/2026. **Branch:** main. **Base:** a1879b6138075447b91b9673cf783c4397d321a2. **Relatório host:** log/info/028_validar_dropin_generico_app_scope_20261230T081147_410247Z.txt. **CI anterior:** #341, execução 52706314756.

## Evidência host

O relatório 028 terminou com RESULTADO_GLOBAL=PASS no user manager systemd do host (systemd CLI 263). Foram confirmados:
- carregamento e aplicação de app-.scope.d/10-cachyos-app-defaults.conf para graphical/none;
- precedência de um override específico interactive/avoid;
- exclusão de unidade cujo nome não começa com app-;
- carregamento do default para nome escapado;
- preservação dos três scopes app-* já ativos, inclusive Slice/ManagedOOMPreference;
- preservação do drop-in OOMD legítimo 10-desktop-oomd-defaults.conf da fase 06;
- limpeza, segundo daemon-reload e verificação pós-limpeza.

A prova não instalou política persistente e não alterou catálogo/manifesto.

## Implementação

A fase 08 agora gera defaults paralelos para app-*.service e app-*.scope e valida unidades ao vivo dos dois tipos, inclusive DropInPaths shell-quoted com parsing fail-closed por shlex. A necessidade de override específico é calculada por tipo de unidade.

O catálogo remove as entradas gráficas redundantes de AppManager, Chromium e Vivaldi. Mantém somente as quatro exceções explícitas de scope: Dolphin, Ghostty, Kando e Kitty. Kando continua interactive/avoid; sua antiga regra manual para session-graphical.slice já foi removida pela migração transacional anterior da fase 08. A auditoria 012 reconhece scopes app-* sem exceção como generic_scope e compara DEFAULT_SCOPE; a auditoria runtime 016 também usa o grupo padrão. O preflight 014 e instalador 015 verificam a nova topologia.

## Plano incremental esperado

- CREATE=1: novo drop-in genérico app-.scope.
- KEEP=12: drop-ins do manifesto host que permanecem desejados.
- UPDATE=1: manifesto identity-v3.
- REMOVE=2: regras gráficas específicas anteriormente instaladas para Chromium e Vivaldi.
- AppManager não é uma remoção: sua regra explícita foi adicionada ao catálogo depois do manifesto host de referência e não estava instalada.
- Total desejado pós-sincronização: 13 drop-ins gerenciados.

O drop-in da fase 06 app-.scope.d/10-desktop-oomd-defaults.conf permanece fora do manifesto da fase 08 e deve ser preservado sem alteração. Processos de scopes que já estavam carregados não são movidos retroativamente; a auditoria pós-instalação deverá observar os estados reais.

## Validação e próximo passo

A CI #341 aprovou o parser shell-quoted antes desta implementação, mas a CI da árvore atual ainda está pendente. NEXT.sh foi removido nesta preparação. Após CI completa PASS em Python 3.12/3.14, compileall, Bash e ausência de NEXT, publicar um commit final isolado com NEXT.sh que execute preflight 014, instalador guardado 015 e auditoria read-only 012. Não instalar a política nem executar comandos no host antes desse handoff.

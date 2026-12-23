# 051 — Resultado da auditoria sanitizada de scopes

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit de coleta:** `0ea7fa0ad459a1a77d081f8c387d0683b3bffe3d`.  
**Relatório:** `log/info/013_auditar_scopes_transitorios_20261223T140614_249192Z.txt`.  
**Etapa:** análise do handoff read-only do coletor 012 e encerramento do NEXT.sh consumido.

## Resultado

- Coletado em 11:06:14 local; user manager READY e catálogo PASS.
- Scopes: scan PASS, quatro reconhecidos (Kitty 2, Vivaldi 1, Kando 1), todos alinhados; dois não classificados.
- Serviços: scan PASS, três reconhecidos (Kitty, Vivaldi, Kando), todos alinhados.
- Consultas sem falhas e sem divergências de política.
- Dolphin, Ghostty, Chromium e Firefox não apresentaram unidades correspondentes carregadas nessa fotografia; isso não prova ausência de processos ou workers.
- Resultado global PASS.

## Limites e interpretação

O relatório preserva apenas agregados e códigos fixos. Os dois scopes não classificados foram descartados individualmente; não há nomes, IDs ou dados que permitam identificar sua finalidade. Não se deve inferir que sejam novos aplicativos, nem acrescentar padrões genéricos ao catálogo.

O coletor runtime 016 havia contado um scope não classificado em uma fotografia própria. O coletor 012 encontrou dois posteriormente. São ferramentas/fotografias distintas; a diferença não identifica o que apareceu ou desapareceu, nem demonstra tendência temporal.

As contagens zero de uma família significam somente ausência de unidade correspondente carregada naquele instante. O coletor não enumera processos KIO e não comprova a ausência de workers sem unidade allowlisted.

## Privacidade e integridade

O relatório confirma que nomes de unidade, identificadores dinâmicos/PIDs, descrições, argumentos, caminhos, valores de ambiente e saídas brutas não foram escritos. Nenhuma unidade foi iniciada/parada/recarregada; nenhuma propriedade, cgroup, política ou configuração persistente/runtime foi alterada. O escopo permaneceu restrito ao user manager e a unidades correspondentes a padrões allowlisted.

A CI disparada pelo commit de sincronização do relatório, workflow [#51351593688](https://github.com/RedHatDarrow/lixeira/actions/runs/51351593688), terminou com sucesso.

## Encerramento e próximo passo

O handoff do coletor 012 foi revisado. O `NEXT.sh` consumido foi removido neste commit; não há comando pendente desse coletor.

O próximo trabalho é a investigação independente e read-only do controlador IO: comparar `cgroup.controllers` e `cgroup.subtree_control` no caminho hierárquico do usuário e nos pais imediatos das unidades catalogadas. Não habilitar controladores, alterar IOWeight ou modificar qualquer política/configuração.

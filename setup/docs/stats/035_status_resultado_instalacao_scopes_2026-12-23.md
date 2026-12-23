# 035 — Resultado da instalação controlada do catálogo de scopes

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Handoff:** `29d0166ee588c757eaa8712d86bc28a60c66ea4b`.  
**Relatório host:** `log/info/019_fase09_instalacao_catalogo_scopes_20261223T035932_854977Z.txt`.

## Resultado geral

<badge>PASS</badge> A instalação persistente do catálogo de scopes da fase 09 foi concluída e verificada. O relatório foi produzido às 03:59:32 UTC de 23/12/2026, sem preservar saída bruta nem identificadores privados.

## Pré-condições e plano

- Catálogo, contrato, mapeamentos e validação: PASS.
- 11 aplicações, cinco regras de scope, 13 drop-ins desejados e zero aplicações pendentes.
- Diretório runtime do user manager READY; conexão com o manager PASS; terminal interativo READY.
- Status da fase 08 PASS e journal identity-v3 COMMITTED antes da instalação.
- Dry-run, contrato do plano e snapshot pré-instalação PASS.
- Plano: quatro CREATE, nove KEEP, um UPDATE do manifesto e nenhum REMOVE.

## Aplicação e pós-verificação

`sync --install` foi chamado uma única vez e terminou com exit code 0. O daemon-reload foi confirmado como concluído. O contador de avisos agregados de reinício de unidades carregadas foi zero.

A pós-verificação confirmou status PASS, journal COMMITTED, 13 drop-ins registrados e estados EXACT=13, AUSENTE=0 e ALTERADO=0. O snapshot pós-instalação passou. Portanto, o estado persistente e a transação identity-v3 estão confirmados.

## Limites e encerramento

O relatório não registra caminhos do host, nomes de unidades, conteúdos, hashes, PIDs, identificadores dinâmicos ou saída bruta. Não houve chamada explícita a rollback, recover ou migração legacy. A fase 08 pode realizar compensação transacional interna caso uma instalação falhe; isso não ocorreu neste resultado PASS.

A validação confirma drop-ins e journal, não a movimentação retroativa de processos já ativos. O relatório não registrou avisos agregados de reinício; não há indicação de aplicativo específico que exija intervenção nesta coleta. KIO, Ghostty e Firefox continuam fora das inferências.

O `NEXT.sh` corrigido foi consumido e não há outra ação de host pendente nesta etapa. Ele foi removido antes deste commit. A política do catálogo permanece como fonte de verdade.

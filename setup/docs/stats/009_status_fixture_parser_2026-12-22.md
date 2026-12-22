# Status 009 — Fase 08: correção da fixture do parser de status legado

**Data:** 22/12/2026  
**Branch:** `main`  
**Base:** `d5d0bf9983be03910961fcdc7c3c9939c1780e66`  
**CI anterior:** workflow #100 (`51166378563`), falha nos dois jobs somente no novo teste de parser.

## Diagnóstico

A regressão pretendia verificar que duas linhas `OK` do `_legacy_status()` fossem contadas como dois drop-ins exatos e que uma linha `AUSENTE` continuasse sendo contada separadamente. A fixture foi construída com os caracteres `\\n` literais dentro de uma única string, não com quebras de linha reais. Por isso, o parser recebeu uma única linha; a implementação não foi a causa.

## Correção

A fixture agora usa `chr(10).join((...))` para criar explicitamente quatro linhas. O parser permanece inalterado: converte somente o marcador allowlisted `OK` para a contagem `EXACT`. Código de produção da fase 08, catálogo e host não foram alterados.

## Estado

Preparação documental e de testes concluída. `NEXT.sh` continua ausente. A nova matriz CI deve passar antes de criar o commit final de handoff.

# Registro de andamento 029 — correção dos testes de compatibilidade do journal legado

**Data:** 21/12/2026  
**Branch:** `main`  
**Commit-base:** `f81c8241d31e7acd9c38f6053c472176e8c49ba5`  
**CI inicial:** run `50928407400`, job `157214278920`, failure  
**CI da correção:** pendente

## Resultado da primeira CI

O workflow compilou os fontes e validou `bash -n NEXT.sh`, mas a suíte com 153 testes registrou 10 erros, todos nos testes novos de compatibilidade:

1. A classe `LegacyPhase05ManifestTests.setUp()` usava `logging.getLogger` sem importar `logging`.
2. As fixtures geravam sequências literais `\\n` em vez de separadores de linha, então não simulavam o formato texto real do journal Bash.

O log do CI confirmou `NameError: name 'logging' is not defined` em todos os métodos da nova classe antes de executar suas asserções.

## Correções

- Importado `logging` no módulo de teste.
- Corrigidos os três escapes de newline das fixtures e da remoção de campo incompleto, de modo que o texto sintético use linhas reais.
- Mantidos os dez testes de compatibilidade (parser, hashes, campos, targets, COMMITTED/PREPARED, alvos exatos, status, rollback bloqueado e install no-op).

Nenhum código de produção foi alterado nesta correção. Nenhuma mudança na SPEC é necessária; a política de compatibilidade e rollback continua definida pela versão 1.29.

## Estado e continuidade

A CI precisa repetir compileall e a suíte completa antes de qualquer nova execução no host. Não executar `NEXT.sh` até o workflow passar. O journal root real e os arquivos de configuração continuam intocados; não houve install, rollback, Polkit, sysctl write, Udev reload/trigger ou controle zram.

Após CI PASS, executar `bash NEXT.sh` como usuário normal, depois de sincronizar `main`. A fase 07 continua bloqueada até `--status` e `--dry-run` passarem no CachyOS.

---

**Fim do registro 029.**

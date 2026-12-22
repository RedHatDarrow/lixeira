# Registro de andamento 036 — correção dos escapes do diagnóstico unittest da fase 07

**Data:** 22/12/2026  
**Branch:** `main`  
**Commit-base:** `41a3ef41c81b2ebb36ad8c879f40c6adb6cf8139`  
**CI inicial:** run `50941478185`, job `157258376990` — failure

## Resultado da primeira CI

A validação de sintaxe Bash e a compilação Python passaram. A suíte executou 176 testes e registrou duas falhas, ambas nos testes novos da instrumentação:

- o parser não reconheceu os cabeçalhos sintéticos porque a expressão regular gerada tinha escapes duplicados em torno dos parênteses;
- as fixtures unittest tinham sequências literais `\\n`, e não delimitadores de linha reais; por isso a extração de 13 casos não funcionou.

Não houve falha nos testes pré-existentes nem alteração de código de política da fase 07 nessa execução.

## Correção

- Ajustados os escapes da regex para reconhecer o formato padrão `FAIL: test_name (module.Class.test_name)`.
- Corrigidas as fixtures para usar quebras de linha reais.
- Mantidos os limites de privacidade: somente identificadores estáticos de teste e nomes de classe de exceção; mensagens e tracebacks continuam descartados.
- Nenhuma configuração do host, drop-in, manifesto ou política foi alterada.

A documentação de implementação e o índice foram atualizados. A SPEC permanece inalterada porque a decisão normativa e a política do host não mudaram.

## Estado

A CI deverá repetir a sintaxe Bash, compileall e a suíte completa antes de restaurar `NEXT.sh`. O host não deve executar novamente o coletor até CI PASS. Nenhuma instalação, reversão, Polkit, alteração de unidade systemd, sysctl, Udev ou zram foi executada.

**Estado:** correção publicada no commit seguinte; CI pendente; `NEXT.sh` permanece ausente até preparação final após validação.

---

**Fim do registro 036.**

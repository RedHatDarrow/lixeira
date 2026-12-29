# Correção final das regex dinâmicas do coletor app-scope

**Data:** 29/12/2026  
**Base:** commit c0d333f04a6f27f0aa2c8c9358f7da91fa56a9bf.  
**CI:** #275 (52585325852).

## Falhas encontradas

A CI #275 passou em compilação/sintaxe, mas dois testes do novo coletor falharam:
- a expressão regular tinha escape duplicado no anchor final, `\\Z`, e não reconhecia o sufixo esperado;
- o teste da fixture usava `MODULE`, enquanto o módulo importado no arquivo tem o alias `M`.

## Correções

- Anchor das três regex dinâmicas normalizado para `\Z`.
- Fixture corrigida para usar o alias real `M`.
- Mantidos os testes positivos das três categorias e de rejeição de nomes fora do padrão.

## Estado

CI desta correção pendente. Nenhuma execução host ou alteração de diretórios ocorreu; NEXT.sh permanece ausente.

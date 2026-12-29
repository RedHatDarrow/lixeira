# 016 — Correção do renderer e ordenação da pendência Ghostty

**Base:** commit `193f3a02f0a23d4d8a6e8195a2fb7af26378f396`  
**CI:** run `52421308853`, jobs Python 3.12 e Python 3.14, ambos SUCCESS.

## Revisão

Após a CI do preflight incremental passar, a inspeção do renderer encontrou duas strings literais adjacentes sem vírgula separadora. Python concatenava os textos em uma única linha; as contagens e o resultado global estavam corretos, mas a apresentação do relatório não respeitava a separação de itens.

## Correção

Foram acrescentadas as vírgulas e reforçado `test_report_contains_only_aggregates_and_fixed_classifications` para verificar cada linha interpretativa individualmente. A pendência de instalação Ghostty na seção 16.1 da SPEC foi movida para a posição 7, com as demais pendências renumeradas sequencialmente.

Nenhuma mudança foi feita no TOML, matcher, instalador identity-v3 ou estado do host. Esta revisão precisa de sua própria CI antes de publicar o handoff final.

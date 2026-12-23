# 066 — Correção da fixture Btrfs com identidades distintas

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** \`main\`.  
**Commit com implementação:** \`a5d7cd3b110500f0d3dfbe1420fe5bb88a5d773b\`.  
**CI inicial:** #184 (\`51408451890\`).

## Falha detectada

A primeira CI da versão 2.18 passou por compilação e sintaxe, mas os dois
ambientes Python falharam no teste preexistente
\`test_btrfs_parser_requires_every_device_path\`.

A fixture simulava dois caminhos Btrfs distintos retornando o mesmo
major/minor. O novo contrato rejeita corretamente uma topologia com duas
entradas que apontam para a mesma identidade de bloco; portanto, a expectativa
antiga da fixture não era coerente com o inventário que o teste dizia modelar.

## Correção

- A fixture agora retorna identidades distintas para os dois caminhos.
- A expectativa passa a exigir ambos os dispositivos.
- A segunda asserção mantém a prova de que, quando um dos caminhos deixa de
  existir, a enumeração fica incompleta e nenhum dispositivo parcial é aceito.
- Nenhum código de produção ou política de I/O foi alterado nesta correção.

## Estado

CI #184: FAIL por uma única falha de fixture (466 testes executados em cada
versão). A revisão de teste foi publicada e precisa de nova CI completa.
\`NEXT.sh\` permanece ausente até a aprovação.

# 002 — Formalização do ciclo periódico de compactação do histórico

**Data:** 24/12/2026 (America/Sao_Paulo)  
**Branch/base:** `main` / `199656621c7b1ecdf4d2f5d6f4efb09165f73952`  
**Tipo:** alteração normativa/documental; sem alteração de código ou política do host.

## Objetivo

Corrigir a interpretação introduzida na consolidação anterior. O arquivo `001_estado_consolidado_setup.md` é uma consolidação periódica, não o único documento permitido em `docs/stats/`.

## Regra estabelecida

A pasta `docs/stats/` funciona por um ciclo periódico de compactação:

1. No início de cada ciclo, `001_estado_consolidado_setup.md` contém o estado consolidado e o contexto ainda necessário à continuidade.
2. Depois da consolidação, cada etapa material gera um novo registro incremental numerado: `002`, `003`, `004` e assim sucessivamente. Os incrementais não são sobrescritos e devem ser lidos após o 001, em ordem numérica.
3. Quando o volume, a extensão ou a redundância justificar nova compactação, atualizar o 001 com todas as informações ainda relevantes do 001 anterior e dos incrementais do ciclo.
4. Depois de conferir a preservação das decisões, evidências, limitações, riscos e pendências importantes, remover da árvore corrente os incrementais absorvidos e reiniciar a sequência em 002.
5. O Git mantém o histórico dos arquivos e versões anteriores. Relatórios operacionais em `log/` continuam separados e imutáveis.

Não existe limite numérico fixo nem obrigação de compactar a cada etapa. O 001 não deve ser atualizado rotineiramente; isso ocorre durante a compactação.

## Arquivos alinhados

- `README.md` da raiz: ordem de leitura e procedimento de registro/compactação corrigidos.
- `setup/docs/SPEC.md`: versão 2.37; seções 3.3 e 4.1–4.5; histórico de revisões.
- `setup/docs/README.md`: índice documental atualizado.
- `setup/docs/README-python-setup.md`: protocolo do ciclo descrito no guia.
- `setup/docs/stats/001_estado_consolidado_setup.md`: removida a instrução incorreta de proibir 002+; inclui o resultado da CI #217 e o ciclo correto.

## Validação e limites

A alteração é documental. Nenhum fonte, teste, catálogo, política systemd, drop-in, configuração ou estado do host foi modificado. Não foi necessária coleta no computador; `NEXT.sh` permanece ausente. A consistência dos caminhos e a numeração foram verificadas na árvore Git; a CI do commit desta etapa, caso disparada, deve ser consultada separadamente.

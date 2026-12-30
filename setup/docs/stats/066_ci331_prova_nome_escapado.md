# CI #331 aprovada para a prova de nome escapado

**Data:** 30/12/2026. **Branch:** `main`. **Commit:** `2960611febb1ab2620617d68e5b80b49d6d70824`.

## Resultado

A CI #331 (execução `52694909306`) concluiu com sucesso nos dois runtimes:
- Python 3.12: 584 testes, PASS.
- Python 3.14: 584 testes, PASS.
- `compileall`: PASS.
- `bash -n NEXT.sh`: PASS.
- Verificação de sintaxe de todos os scripts Bash sob `setup/`: PASS.

A suíte inclui regressão para a montagem dos argumentos do scope com sequência literal escapada e propriedades explícitas de Slice/OOM. A revisão anterior restaurou a declaração/atribuição de `escaped_snapshot` antes da CI aprovada, eliminando a referência indefinida no guard de controle.

## Limites e próximo passo

A CI confirma compilação, testes automatizados e sintaxe. Não comprova a descoberta de drop-ins pelo user manager systemd do host, que continua sendo a finalidade da prova controlada 028. O `NEXT.sh` permanece ausente durante esta sincronização documental e será publicado somente como commit isolado final, executando exclusivamente a ferramenta 002. Nenhum catálogo, política persistente ou drop-in OOMD foi alterado.

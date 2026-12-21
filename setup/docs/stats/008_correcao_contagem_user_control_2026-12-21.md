# Registro de andamento 008 — correção da contagem de raízes user.control

**Data:** 21/12/2026  
**Projeto:** `setup/` — `RedHatDarrow/lixeira`  
**Branch:** `main`  
**Commit-base:** `14c5e4f924eaa1ac9dc773d0cf970bdee2e11443`  
**Natureza:** correção factual de documentação  
**Código ou política do host alterados:** não  
**Comandos executados no host:** não

## Correção

O registro 007 descreveu incorretamente que o coletor 004 havia reconhecido três raízes `user.control`. A leitura do próprio relatório 002 e do código 004 mostra que ele tinha duas raízes `user.control`:

1. `persistent_user_control` — configuração persistente;
2. `runtime_user_control` — configuração runtime.

As outras duas categorias apresentadas no relatório (`persistent_user_config` e `runtime_user_config`) eram diretórios de configuração normal, não diretórios `user.control`.

O relatório 002, portanto, registra zero drop-ins nas duas raízes `user.control` verificadas pelo coletor 004 e três `DropInPaths` não classificados. A limitação que motivou o coletor 005 permanece a mesma: não se podia afirmar que os três caminhos desconhecidos não pertenciam a uma raiz `user.control` não reconhecida.

## Arquivos corrigidos

- `docs/stats/007_correcao_coleta_user_control_2026-12-21.md`: será preservado sem edição; a contagem correta é registrada neste novo documento.
- `docs/SPEC.md`: corrige a referência às duas raízes conhecidas e atualiza a versão para 1.19.
- `docs/README.md`: inclui este registro 008 no índice.

Nenhum código, coletor, NEXT.sh, relatório de host ou configuração do sistema foi alterado. O coletor 005 continua sendo a próxima ação pendente no host; ele ainda deve inspecionar todos os DropInPaths contendo `user.control`.

---

**Fim do registro 008.**

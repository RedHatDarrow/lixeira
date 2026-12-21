# Registro de andamento 019 — correção do NEXT.sh e validação de sintaxe

**Data:** 21/12/2026  
**Branch:** `main`  
**Commit anterior:** `401f2af4f7a95b24f643c86857eb1024456fd6c8`

A revisão do diff do commit anterior detectou barras invertidas literais antes das expansões de variáveis do `NEXT.sh`, introduzidas ao gerar o texto do arquivo. O script não foi executado no host. O arquivo foi corrigido para derivar a raiz por meio de `$0` e usar variáveis Bash normais, sem interpolação adicional.

O workflow agora executa `bash -n NEXT.sh` antes de compilar o código Python e executar os testes. A CI anterior do coletor 007 passou: compilação aprovada e **128 testes OK**; essa execução não validava a sintaxe do shell. A nova verificação será confirmada no workflow acionado por este commit.

Nenhuma alteração de configuração do host foi feita. A coleta de fase 05 continua pendente e deve ocorrer somente depois de pull, executando `bash NEXT.sh` como usuário normal.

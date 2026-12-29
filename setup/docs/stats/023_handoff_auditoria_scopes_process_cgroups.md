# Handoff host — auditoria de scopes não classificados por processos/cgroups

**Data:** 28/12/2026  
**Base de implementação:** `38bd1594794c79f55d34433f4d3e7137790473c3`  
**CI aprovada:** run #247 / `52437071990`  
**Etapa:** coleta host da pendência 4 da SPEC 2.55.

## Validação

A CI #245 falhou na compilação porque a primeira árvore Git publicou o hash de blob como conteúdo dos dois novos arquivos. A referência foi corrigida em `db9b24d`. A CI #246 então executou a suíte e encontrou três falhas nos testes novos: comparação list/tuple na validação de ControlGroup e uma asserção incorreta que exigia ausência do caminho em um objeto de parsing transitório. O comparador foi corrigido para tuplas e o teste passou a verificar as chaves do objeto; a sanitização é testada no relatório persistido.

A CI #247 concluiu com sucesso:
- Python 3.12: 533 testes, compileall e sintaxe Bash PASS.
- Python 3.14: 533 testes, compileall e sintaxe Bash PASS.

## Handoff

O commit final desta etapa publica `NEXT.sh` na raiz. Após sincronizar a branch `main`, execute:

    ./NEXT.sh

Condições:
- executar na raiz do clone, em terminal interativo/TTY;
- usar a conta normal, sem sudo ou Polkit;
- não iniciar/encerrar aplicativos para produzir carga ou amostras;
- não executar instalador, sync, rollback, recovery ou daemon-reload;
- permitir a fotografia do estado corrente e retornar o relatório sanitizado 027.

O NEXT valida que `PROJETO` é o symlink `setup/` e executa somente o coletor 023. O relatório esperado é `log/info/027_auditar_scopes_process_cgroups_<timestamp>.txt`. Nomes das unidades e rótulos curtos `comm` aparecem somente no terminal local TTY; não são gravados. Ao retornar o arquivo, descreva apenas o nome/finalidade dos aplicativos que conseguir reconhecer com segurança, sem enviar PIDs, command lines ou caminhos de cgroup.

## Estado da política

Nenhuma regra foi adicionada a `data/app-policy.toml`. Nenhum drop-in, slice, cgroup, peso, controlador, scheduler, serviço, processo ou configuração foi alterado. A associação processo→scope é evidência de pertencimento na fotografia, não prova independente da finalidade do aplicativo. Não publicar novos commits enquanto o handoff estiver pendente.

# Registro de andamento 023 — correção do NameError no coletor 008

**Data:** 21/12/2026  
**Branch:** `main`  
**Commit-base:** `c8a29781ce4bb0a41d575471bf34167f7d5346d9`  
**Estado da CI:** pendente neste commit

## Falha observada no host

Na execução de `./NEXT.sh`, o coletor encerrou com:

```
ERRO: diagnóstico não concluído (NameError).
```

A inspeção do código identificou a causa exata: `write_report()` chamava `has_symlink_component(REPORT_DIR)`, mas o coletor 008 não definia essa função. O mesmo guard já existe no coletor 007. Como `main()` chama `collect()` antes de `write_report()`, a exceção ocorreu na etapa final de gravação, depois que a sequência de comandos diagnósticos retornou.

Nenhum relatório 006 foi criado. Portanto, essa execução não fornece os nomes dos testes que falharam nem as causas de `--status` e `--dry-run`; não se deve inferir esses resultados a partir do NameError.

## Correção

- Adicionada ao coletor 008 a implementação de `has_symlink_component()` já usada no coletor 007.
- O guard continua verificando componentes com `lstat()`, recusando symlinks e tratando erros de inspeção como caminho inseguro.
- A checagem acontece antes de criar `log/info/` e antes de abrir o novo relatório; o restante do fluxo de coleta e a lista de informações sanitizadas não mudam.
- Acrescentados quatro testes de regressão para caminhos normais/inexistentes, componente symlink, criação segura do relatório e recusa de diretório de relatório com ancestral symlink.

## Validação e documentação

O guard foi exercitado isoladamente com caminhos normais e symlink: PASS. A simulação confirmou que o caminho symlink é recusado sem criar o diretório de relatório no destino.

A suíte e o workflow GitHub Actions serão a validação automatizada definitiva desta alteração; o resultado ainda está pendente no momento deste registro. A documentação do projeto aponta este registro e descreve o defeito e sua correção.

A SPEC não foi alterada: não houve mudança normativa, funcional ou de política do sistema, apenas correção de um defeito na ferramenta de diagnóstico.

## Estado e continuidade

- A configuração sysctl/Udev permanece intocada; nenhuma instalação, reversão, escrita runtime, ação Udev, controle zram ou chamada Polkit foi adicionada.
- A fase 05 continua sem validação host concluída, pois ainda falta obter o relatório sanitizado 006.
- A fase 07 permanece bloqueada.
- Após a CI aprovar, executar novamente `bash NEXT.sh` como usuário normal, depois de sincronizar a `main`. Revisar o relatório 006 antes de qualquer correção da fase 05.

---

**Fim do registro 023.**

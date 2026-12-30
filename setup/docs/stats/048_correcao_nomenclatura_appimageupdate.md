# 048 — Correção da nomenclatura AppImageUpdate

**Data:** 29/12/2026 (America/Sao_Paulo)  
**Base:** `main`, `815121a55249f58c7c60b6e2969bc84769f9b73a`.  
**CI da implementação:** #301 — aprovada em Python 3.12 e 3.14, suíte completa, compileall e sintaxe Bash PASS.

## Correção documental

O registro 047 usou incorretamente o rótulo `AppImageUpdateTool` ao descrever o segundo basename allowlisted. A documentação oficial distingue dois componentes:

- `AppImageUpdate`: interface gráfica.
- `appimageupdatetool`: ferramenta de linha de comando.

Referências:
- [AppImage — Software Overview](https://docs.appimage.org/introduction/software-overview.html).
- [AppImageCommunity/AppImageUpdate](https://github.com/AppImageCommunity/AppImageUpdate).

O código do coletor já usava os basenames normalizados `appimageupdate` e `appimageupdatetool`, comparados por `casefold()`; portanto, esta correção é documental e não exige alteração do código nem nova mudança de política. A CI #301 validou o código e os testes da extensão.

## Estado

A extensão do coletor 023 passou na CI #301. O relatório 027 atualizado ainda depende de uma nova coleta host; o próximo commit será o handoff isolado `NEXT.sh`, chamando apenas o coletor read-only. Não é necessário fornecer saída de terminal ou fechar AppManager/serviços auxiliares.

A prova mutável `002_validar_dropin_app_scope.py` permanece bloqueada até que a origem e a finalidade dos dois scopes `app-*` e a preservação de suas políticas estejam compreendidas. Nenhuma política ou configuração do host foi modificada.

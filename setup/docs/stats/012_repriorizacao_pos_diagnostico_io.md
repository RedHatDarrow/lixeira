# 012 — Repriorização após o diagnóstico de I/O e definição da próxima etapa

**Data:** 25/12/2026 (America/Sao_Paulo)  
**Branch/base:** `main` / `68f198e6b26d3ead7fc6611ffdbeeaffd02d7789`  
**Tipo:** decisão de prioridade e preparação de auditoria read-only; nenhuma alteração no host.

## Decisão

O usuário decidiu avançar para uma etapa que não dependa de balanceamento proporcional de I/O no hardware atual. O diagnóstico de capacidade anterior classificou os mecanismos de controle proporcional como disponíveis, porém inativos, e a configuração efetiva observada não oferece balanceamento de I/O aplicável à sessão.

A trilha de atribuição de PSI de I/O por serviço/cgroup, iniciada no registro 011, fica suspensa neste host. Não haverá novas coletas específicas de I/O para identificar o serviço sob pressão, nem tentativa de habilitar `IOAccounting=`, BFQ, IOCost, alterar scheduler, propagar controladores ou modificar `IOWeight`. A intenção portátil `IOWeight=300` permanece no projeto para equipamentos/cenários compatíveis; a limitação observada não deve ser generalizada a outros hardwares.

## Próxima etapa escolhida

A próxima atividade concreta será observar Ghostty e Firefox executados pelos caminhos habituais do ambiente e confirmar as unidades/scopes systemd que realmente aparecem. Isso avança a cobertura de lançamento e a fase 10 sem depender de controle de I/O.

A implementação já contém o coletor read-only `tools/info/012_auditar_scopes_transitorios_readonly.py` e sua suíte `tests/test_info_collector_012.py`. O coletor reconhece candidatos fixos de serviços/scopes Ghostty e Firefox, consulta propriedades allowlisted do systemd do usuário e compara slice/`ManagedOOMPreference` com o matcher de produção e o catálogo. Ele descarta identificadores dinâmicos, PIDs, caminhos de cgroup, descrições, argumentos e ambiente do relatório. Os testes existentes cobrem os padrões conhecidos, variantes, matcher de produção e sanitização.

Os relatórios históricos desse coletor registraram zero unidades Ghostty/Firefox nas fotografias anteriores. Isso significa apenas que não havia correspondências carregadas naqueles instantes; não prova ausência de unidades quando os aplicativos estão em execução. Por isso, a nova fotografia deverá ser feita com ambos abertos pelos atalhos/menus/caminhos normais e mantidos abertos durante a consulta.

## Critérios para a decisão posterior

- Se as unidades encontradas corresponderem aos padrões já cobertos pelo catálogo, confirmar a distribuição de slice e preferência OOM; não alterar TOML sem divergência.
- Se surgir uma unidade real não coberta, identificar a família por evidência observada antes de propor padrão novo. Não usar contagens de scopes não classificados para inferir identidade.
- Só avançar com alteração do catálogo se houver uma lacuna demonstrada; preservar o classificador central TOML/systemd e os mecanismos nativos dos launchers.
- A fotografia é read-only e instantânea: não inicia, encerra, reinicia ou move aplicações/unidades, não muda configuração e não mede desempenho.

## Estado desta etapa

Nenhum código, teste, catálogo, configuração, política, cgroup ou estado do host foi alterado. A SPEC foi atualizada para priorizar a auditoria Ghostty/Firefox e registrar a suspensão da trilha I/O no host atual. O handoff via `NEXT.sh` será preparado em commit final isolado somente após a validação automatizada desta atualização documental; não haverá commit após esse handoff enquanto a execução host estiver pendente.

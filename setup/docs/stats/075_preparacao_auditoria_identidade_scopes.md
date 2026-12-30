# 075 — Preparação do handoff de auditoria de identidade pós-instalação

**Data:** 30/12/2026. **Branch:** main. **Base:** e508967076384bd8f581f3db2a722acebf8dc593.  
**Resultado host anterior:** stats/074 e relatórios 018/019/013.  
**CI de documentação anterior:** execução 52791341062, Python 3.12/3.14 (589 testes por runtime), compileall e Bash PASS.

## Motivação

A pós-auditoria 012 confirmou dois scopes `generic_scope` alinhados ao fallback graphical/none e registrou `scope_unclassified_total=2`. Esses dois contadores representam grupos distintos: generic_scope é reconhecido como regra de política default, enquanto os dois unclassified não possuem uma família reconhecida. Nenhum dos dois grupos tem identidade funcional estabelecida pelo relatório 013.

A auditoria 012 descarta unidades desconhecidas individualmente e persiste somente a contagem agregada. Não é válido escolher aplicativos ou criar exceções no catálogo a partir desse número. A instalação genérica permanece concluída e não deve ser repetida.

## Coletor já existente

A investigação usa exclusivamente `tools/info/023_auditar_scopes_process_cgroups_readonly.py`, com regressões em `tests/test_info_collector_023.py`. O coletor foi projetado para manter como candidatos:
- scopes sem família específica (`family is None`);
- scopes `generic_scope`, porque fallback de política não equivale a identidade de aplicativo.

A correlação exige correspondência segura entre o ControlGroup reportado pelo systemd --user e os cgroups dos processos do usuário. A leitura de processos valida PID/starttime e cgroup; a origem de `/proc/PID/exe` e a assinatura minimizada do daemon AppManager são reduzidas a categorias fixas. Nomes dinâmicos, caminhos, PIDs, argv, variáveis de ambiente e saída bruta não são persistidos.

O indicador do modo `--background-update` demonstra somente que o processo foi iniciado com essa assinatura; não prova que downloads ou instalações estejam ocorrendo. O resultado final é fotografia da sessão no momento da coleta.

## Preparação e salvaguardas

Esta etapa altera somente documentação. Não executa o coletor, não modifica host, TOML, manifesto, drop-ins ou runtime e não inicia/para/reinicia processos/unidades. A instalação phase09 não será executada novamente; a prova temporária mutável 002 também não será repetida.

`NEXT.sh` permanece ausente durante a preparação e a CI. Depois da CI, um commit isolado final publicará um NEXT.sh que valida o checkout, exige usuário normal/terminal interativo e chama exclusivamente o coletor 023. Não haverá sync, install, rollback, daemon-reload ou controle de unidades.

## Resultado esperado

O relatório sanitizado `027_auditar_scopes_process_cgroups_<timestamp>.txt` deve permitir revisar por ordinais/famílias/prefixos e buckets fixos:
- quantos scopes candidatos foram consultados e se as propriedades/cgroups estavam disponíveis;
- quantos tinham processos associados, sem expor a identidade desses processos;
- a distribuição efetiva de Slice/OOM e de origem executável;
- se a assinatura de modo do daemon AppManager apareceu, sem confundir modo de inicialização com atividade de atualização.

Falhas de consulta, cgroups inválidos, caminhos ambíguos ou ausência de associação permanecem sem atribuição. Nenhum resultado autoriza por si só alterar o catálogo; eventual proposta exigirá análise da evidência e nova etapa documentada.

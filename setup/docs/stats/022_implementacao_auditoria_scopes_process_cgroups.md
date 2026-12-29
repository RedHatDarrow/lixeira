# Implementação da auditoria read-only de scopes por processos/cgroups

**Data:** 28/12/2026  
**Base:** `main`, commit `641518b4b6c2fb18eb7ca4b85cbb4e372cda372a`  
**Etapa:** preparação do diagnóstico da pendência 4 da SPEC 2.53.

## Objetivo

Investigar os scopes ativos que as auditorias 012/016/020/021 contam como não classificados, sem persistir nomes de unidades ou identidades de processos e sem alterar `data/app-policy.toml`.

## Implementação

Novo coletor `tools/info/023_auditar_scopes_process_cgroups_readonly.py` e suíte `tests/test_info_collector_023.py`.

- Reutiliza a allowlist de scopes do coletor 012 e os parsers seguros de `/proc` do coletor 022, evitando uma segunda classificação de aplicativos.
- Enumera scopes carregados no user manager, exclui `init.scope` e os padrões já reconhecidos, e consulta apenas `Id`, `ActiveState` e `ControlGroup` dos candidatos desconhecidos.
- Aceita somente ControlGroup absoluto, canônico, sob a raiz cgroup do usuário efetivo e cujo último componente coincide exatamente com a unidade consultada.
- Examina diretórios numéricos em `/proc` somente quando pertencem ao UID efetivo. Lê primeiro `cgroup`; só para caminhos que coincidem por componentes com um scope candidato lê `stat`/ `comm`, repete `cgroup` e `stat`, e exige PID/starttime e caminho estáveis.
- Associação por caminho é exata por componentes; não usa substring/prefixo textual. Candidatos com ControlGroup duplicado, fora da raiz, inválido ou sem confirmação permanecem sem atribuição.
- A visão local é exibida somente em terminal TTY e mostra o nome de unidade e rótulos `comm` estritamente sanitizados. O relatório 027 persiste apenas contagens/estados fixos; não contém nomes, PIDs, starttimes, paths, UID, PPID, argumentos, ambiente ou saída bruta.
- `comm` é um rótulo curto que pode ser truncado ou alterado; não prova nome/finalidade do aplicativo. A associação prova apenas localização no cgroup na fotografia.

## Arquivos

- `tools/info/023_auditar_scopes_process_cgroups_readonly.py` — coletor read-only.
- `tests/test_info_collector_023.py` — testes de validação de comandos, propriedades, raiz/caminhos, correlação e subcgroups, ambiguidades, privacidade, view local e escrita segura.
- `tools/info/README.md`, `docs/README-python-setup.md`, `docs/README.md`, `docs/SPEC.md` — documentação e plano de continuidade.

## Limites e segurança

O coletor não lê `cmdline`, `environ`, executáveis, PPID, arquivos de perfil, histórico ou conteúdo do usuário. Não inicia/encerra processos, não controla unidades/cgroups, não chama sudo/Polkit, não executa install/rollback/recovery/daemon-reload e não altera catálogo, drop-ins, políticas, controladores, pesos ou scheduler. Não deve ser executado como root.

Um resultado PASS indica apenas que a enumeração/correlação terminou sem falhas conhecidas dentro dos limites. Zero processos associados não prova ausência histórica nem finalidade do scope. Nenhuma regra TOML pode ser criada automaticamente.

## Estado

Implementação e testes adicionados ao branch de trabalho; **CI ainda pendente** nesta revisão. Nenhuma coleta host foi executada. Nenhuma mudança de política/configuração foi feita. O próximo passo é validar a suíte em Python 3.12/3.14; somente depois publicar um NEXT.sh isolado para executar este coletor como usuário normal.

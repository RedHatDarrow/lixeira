# Preparação da prova de drop-ins genéricos em scopes app-*

**Data:** 29/12/2026  
**Escopo:** implementar ferramenta temporária e preparar handoff; sem execução host nesta etapa.

## Base técnica

A documentação oficial do systemd 262 descreve a busca de drop-ins em diretórios gerados pelo truncamento progressivo dos nomes após hífens, e os tipos de unidade recebem as opções de resource control compatíveis. Scopes suportam Slice e ManagedOOMPreference e podem ser criados transitoriamente com systemd-run --scope.

Referências:
- https://www.freedesktop.org/software/systemd/man/262/systemd.unit.html
- https://www.freedesktop.org/software/systemd/man/262/systemd.resource-control.html
- https://www.freedesktop.org/software/systemd/man/262/systemd.scope.html
- https://www.freedesktop.org/software/systemd/man/262/systemd-run.html

A execução real continua necessária para comprovar o carregamento e os valores efetivos no user manager do host CachyOS.

## Ferramenta

Foi criada tools/maintenance/002_validar_dropin_app_scope.py. É uma prova temporária controlada, não um coletor somente leitura. Exige usuário normal, terminal TTY, systemd 262, user manager conectado e o diretório systemd do usuário presente no unit search path.

A ferramenta captura em memória as propriedades dos scopes app-* já ativos. Recusa prosseguir se houver uma unidade ativa não graphical sem drop-in específico capaz de preservar sua política; depois do daemon-reload temporário e após a limpeza, compara novamente as propriedades existentes.

Após confirmação literal, escreve somente:
- app-.scope.d/10-cachyos-app-defaults.conf, com graphical/none;
- app-scopeprobe-interactive-.scope.d/90-cachyos-app-policy.conf, com interactive/avoid.

Inicia três comandos sleep em scopes randômicos próprios: app-* com regra padrão, app-* com override interativo e controle fora do prefixo app-. Inspeciona DropInPaths, Slice e ManagedOOMPreference. Depois para apenas os próprios scopes, remove arquivos apenas com identidade device/inode original, remove diretórios próprios somente se vazios e executa daemon-reload para descartar a configuração temporária.

O relatório 028 contém estados fixos e não persiste nomes de unidades, PIDs, caminhos, ambiente ou saída bruta. Se a parada/limpeza/preservação não puder ser confirmada, a ferramenta marca FAIL e preserva objetos que não possa remover com segurança. Não repetir uma execução incompleta antes de revisar o relatório e o estado do user manager.

## Testes e documentação

Foi adicionada uma suíte de testes para parsing das propriedades, os três cenários, recusa de diretórios inseguros/não vazios, criação exclusiva e limpeza por identidade. SPEC, guia Python e README de manutenção foram atualizados.

## Estado

- Nenhuma alteração em src/08_app_policy.py, data/app-policy.toml ou drop-ins persistentes.
- Nenhuma execução host nesta etapa.
- CI workflow 52503951304: PASS, 542 testes em Python 3.12 e 542 em Python 3.14; compileall e verificações Bash PASS.
- NEXT.sh ainda não foi publicado; será adicionado como último commit somente após CI aprovada.

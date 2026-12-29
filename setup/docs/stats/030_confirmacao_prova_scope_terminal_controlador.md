# Correção da confirmação interativa da prova app-.scope

**Data:** 29/12/2026  
**Relatório analisado:** log/info/028_validar_dropin_generico_app_scope_20261229T171017_832518Z.txt  
**Base:** main, commit c1ca581baa87307fb040832144f94aadfe1503a9.

## Diagnóstico

O último relatório 028 registrou:

- RESULTADO_GLOBAL=BLOCKED
- error_code=INTERACTIVE_STDIN_REQUIRED
- systemd_cli_major_detected=UNKNOWN, pois o bloqueio ocorreu antes da consulta de versão.
- Todos os testes de comportamento em NOT_RUN.
- Todos os itens de limpeza em NOT_REQUIRED.

Nenhum drop-in, diretório ou scope temporário foi criado; nenhum daemon-reload ocorreu; catálogo e políticas persistentes permaneceram intactos.

O gate anterior dependia de sys.stdin.isatty(). O resultado mostra que o stdin herdado pelo processo estava redirecionado, mesmo que o usuário tenha iniciado a operação a partir de uma sessão de terminal. Isso não exige relaxar a confirmação nem permitir execução sem terminal.

## Correção

A ferramenta agora exige:
- saída padrão conectada a TTY, para que as instruções e o resultado fiquem visíveis;
- terminal controlador real acessível por /dev/tty, aberto sem adquirir um terminal controlador novo;
- confirmação literal TESTAR SCOPES APP lida diretamente do terminal controlador.

O stdin herdado deixa de ser pré-requisito. Sem terminal controlador, falha ao abrir /dev/tty, saída não interativa ou EOF na confirmação, a prova bloqueia antes de criar artefatos. A confirmação não é gravada em log.

## Salvaguardas mantidas

A compatibilidade mínima systemd CLI >=248 e todos os demais gates permanecem: execução sem root, user manager ativo, unit search path, slices carregadas, diretórios sem colisões, snapshot de scopes app-* existentes e comparação de propriedades após reload. A ferramenta continua a criar somente dois drop-ins temporários e três scopes sleep próprios, limpar por identidade device/inode e gravar relatório agregado sem nomes de unidades, PIDs, caminhos ou saída bruta.

## Testes

A suíte acrescenta testes para:
- aceitar stdin redirecionado quando há terminal controlador e stdout TTY;
- continuar recusando stdout não interativo;
- recusar ausência de /dev/tty ou descritor que não seja terminal;
- ler a confirmação através do terminal controlador;
- tratar EOF como operação bloqueada.

## Estado

- Correção de entrada interativa implementada e documentada.
- CI ainda pendente nesta etapa.
- Nova prova host ainda não realizada.
- Nenhuma política persistente ou configuração host foi alterada.
- O handoff NEXT.sh será publicado apenas após CI aprovada, como commit isolado final.

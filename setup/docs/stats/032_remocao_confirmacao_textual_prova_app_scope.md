# Remoção da confirmação textual redundante da prova app-.scope

**Data:** 29/12/2026  
**Base:** `main`, commit `8fc82168a2990d6d67e89c9536d453c0e1fcd7bb`.  
**Motivo:** solicitação do usuário para eliminar a frase literal exigida depois de executar `./NEXT.sh`.

## Diagnóstico

A frase `TESTAR SCOPES APP` havia sido adicionada como uma segunda autorização interativa após o usuário iniciar manualmente um handoff dedicado. Ela não era requisito do systemd nem contribuía para validar o comportamento de drop-ins. O `NEXT.sh` é um arquivo isolado, publicado como último commit e só executado por ação explícita do usuário; repetir a autorização com uma frase digitada era redundante. A exigência de stdout TTY e `/dev/tty` existia somente para suportar esse prompt.

## Alterações

- Removidos a constante da frase, leitura de `/dev/tty`, funções de validação de TTY e gate textual.
- A ferramenta não pausa para pedir entrada e não exige terminal interativo.
- A execução continua recusada sob root e mantém systemd CLI >=248, conexão ao user manager, unit search path, slices de destino, nomes aleatórios, verificação de diretórios seguros/vazios e snapshot dos scopes app-* ativos.
- A prova ainda cria somente dois drop-ins temporários e três scopes sleep próprios, verifica as propriedades efetivas, preserva scopes preexistentes e limpa apenas objetos cuja identidade device/inode continua igual.
- Se não for possível parar os scopes, o comportamento conservador de não remover os drop-ins permanece.
- Atualizados SPEC, README de manutenção, índice de documentação e testes.
- `NEXT.sh` removido durante a preparação; será adicionado somente como último commit após CI aprovada.

## Validação

O novo teste exercita o preflight completo com dependências isoladas e prova que ele não requer TTY nem confirmação. CI pendente nesta etapa. Nenhuma execução host, alteração de catálogo ou política persistente foi realizada.

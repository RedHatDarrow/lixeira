# 050 — Correção da CI da leitura minimizada de cmdline do AppManager

**Data:** 29/12/2026 (America/Sao_Paulo)  
**Base:** main, commit fe2d20c7e6d3341746dc5f18c6ad552489f5e008.  
**CI:** #305, execução 52656964323.  
**Tipo:** correção de implementação/testes e registro incremental; sem coleta ou alteração no host.

## Resultado da CI #305

A execução falhou nos dois jobs (Python 3.12 e Python 3.14). As etapas de validação de sintaxe do NEXT.sh, sintaxe Bash e compileall passaram. A suíte executou 570 testes e apresentou três falhas, reproduzidas nos dois runtimes:

1. O fixture de /proc/PID/cmdline usava separadores escritos com escaping duplo e, portanto, não simulava bytes NUL reais; a assinatura correta era classificada como INVALID.
2. Um processo com somente argv[0] é um caso válido de cmdline, mas o leitor tratava a ausência de argv[1] como INVALID em vez de NO.
3. O teste de privacidade encontrou o texto do token fixo na explicação estática do relatório. Embora não fosse dado de processo, a saída persistida não precisa repetir esse argumento.

## Correções

- Os fixtures usam agora o escape Python correto para bytes NUL e newline.
- Após descartar argv[0], EOF imediato representa processo sem segundo argumento e resulta em NO. Conteúdo truncado sem terminador NUL continua INVALID.
- O leitor continua byte a byte: descarta argv[0] sem armazená-lo, compara somente argv[1] ao token da allowlist, limita o comprimento e consulta somente um byte adicional para rejeitar argumentos extras.
- O texto persistido descreve a comparação com uma opção fixa da allowlist, sem expor o token. Nenhuma linha de comando ou argumento bruto é escrito.
- O resultado YES continua significando apenas modo de inicialização do daemon AppManager, não atividade de download/instalação.

## Estado

A correção foi publicada em novo commit de código/documentação, sem NEXT.sh. A CI de reteste ainda está pendente. Não houve coleta host, alteração de app-policy.toml, drop-in, unidade, slice ou cgroup. A prova mutável genérica app-.scope permanece suspensa.

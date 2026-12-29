# Correção do preflight da prova app-.scope

**Data:** 29/12/2026  
**Relatórios analisados:**
- `log/info/028_validar_dropin_generico_app_scope_20261229T115724_242186Z.txt`
- `log/info/028_validar_dropin_generico_app_scope_20261229T115734_419621Z.txt`

## Resultado das tentativas

As duas execuções foram bloqueadas antes da criação dos drop-ins temporários ou dos scopes de teste.

| Tentativa | Resultado | Causa |
|---|---|---|
| 1 | BLOCKED | `INTERACTIVE_TTY_REQUIRED` |
| 2 | BLOCKED | `REQUIRED_COMMAND_MISSING` |

Em ambas, os campos de validação dos três cenários ficaram NOT_RUN. Nenhum daemon-reload foi executado, nenhum processo/scope foi iniciado, nenhum arquivo de drop-in foi criado e nenhuma política foi alterada.

Os campos de limpeza foram registrados como PASS pela versão anterior mesmo sem haver artefatos criados. Isso era um no-op, mas não era a semântica apropriada; a correção passa a registrar NOT_REQUIRED quando não há scope, arquivo ou diretório criado.

## Causa técnica identificada

A versão anterior exigia `shutil.which("systemd")` para obter a versão do gerenciador, embora o teste opere exclusivamente sobre o user manager e já dependa de `systemctl`. Em sistemas Arch/CachyOS, o executável do daemon pode não estar disponível com esse nome no PATH, apesar de `systemctl`, `systemd-run` e `systemd-analyze` estarem instalados.

A correção remove essa dependência desnecessária e lê a versão por `systemctl --version`. A descoberta de comandos passa a indicar um código sanitizado específico para cada requisito ausente. A verificação de TTY diferencia stdin de stdout, e o motivo passa a ser exibido no terminal.

## Alterações desta etapa

- Corrigir resolução de comandos e leitura da versão systemd.
- Distinguir `INTERACTIVE_STDIN_REQUIRED` de `INTERACTIVE_STDOUT_REQUIRED`.
- Marcar preflight explicitamente como BLOCKED quando falhar.
- Usar NOT_REQUIRED para limpeza não executada por ausência de artefatos.
- Preservar a verificação dos scopes app-* existentes antes/depois do reload.
- Acrescentar testes unitários para as causas reportadas e resolução de dependências.
- Remover o NEXT.sh usado pelo handoff anterior; o novo será publicado apenas como último commit depois da CI.

## Estado

Nenhum código de produção `src/08_app_policy.py`, TOML, drop-in persistente ou configuração host foi alterado. A semântica de `app-.scope.d` continua sem validação no host. A próxima ação será repetir a prova corrigida somente após CI aprovada.


## Revisão adicional

A CI #52516223576 encontrou exclusivamente o escape duplicado na expressão regular e na fixture da versão systemd (um teste falhou em cada runtime; os demais 545 passaram). Ambos foram corrigidos; a CI desta revisão será a validação de referência.


## Validação automatizada

CI #52516453270 aprovada: 546 testes em Python 3.12 e 546 em Python 3.14; `compileall` e checks Bash PASS. O parser corrigido identifica a versão através de `systemctl --version`, e a suíte cobre os códigos específicos de TTY/comandos ausentes. A prova efetiva no host ainda está pendente.

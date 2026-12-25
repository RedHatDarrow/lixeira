# Handoff host da observação de responsividade

**Data:** 24/12/2026  
**Implementação:** 14d42b93283ee7d70e747efbe6aea988c0d0ff01  
**Sincronização documental:** 79d2980611677fc7a707001687502762d2245ebc  
**CI da implementação:** #224 — sucesso.  
**CI da sincronização documental:** #225 — sucesso.

## Validação

As duas execuções aprovaram 501 testes em Python 3.12 e 501 em Python 3.14,
compileall e sintaxe Bash. A #224 validou o coletor 020, a extensão
allowlisted de io.pressure e os testes associados. A #225 validou as
correções documentais e o estado de continuidade.

## Handoff publicado

NEXT.sh na raiz valida que PROJETO resolve para setup/ e executa apenas o
coletor tools/info/020_observar_responsividade_readonly.py, como usuário
comum, sem sudo, com terminal interativo. A execução foi fixada em janela
de 900 segundos (15 minutos) e intervalo de 10 segundos.

O usuário pode marcar a percepção com 0 (normal), 1 (pequeno atraso),
2 (lentidão perceptível) ou 3 (travamento severo), seguido de Enter.
q encerra cedo. Somente códigos numéricos, tempo transcorrido e índice da
última amostra são gravados; texto livre não é preservado.

O relatório esperado é
log/info/024_observar_responsividade_<timestamp>.txt. Nenhuma coleta foi
executada nesta etapa e nenhum estado do host foi alterado. O NEXT.sh é o
último commit antes da intervenção do usuário. Não realizar novos commits
até receber e analisar o relatório.

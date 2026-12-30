# 078 — Handoff de observação de responsividade pós-regra genérica

**Data:** 30/12/2026. **Branch:** main. **Base:** 91bc59d0800e2dee3feb6809718fdc16007362b9.  
**CI da preparação:** #52794360358 — 589 testes em Python 3.12 e 589 em Python 3.14, `compileall` e sintaxe Bash PASS.

## Objetivo

Observar a responsividade prática após a instalação da regra genérica `app-*.scope`, sem repetir instalação ou auditoria de identidade. O foco desta etapa é CPU/memória e a experiência percebida; I/O continua sem proposta de ajuste enquanto não houver balanceamento proporcional ativo neste host.

## NEXT.sh final

O script valida:
- resolução canônica de `PROJETO` → `setup/`;
- diretório `setup/` real e coletor 020 como arquivo regular, não symlink;
- execução como usuário normal, nunca root;
- terminal interativo de entrada/saída.

Em seguida chama exclusivamente:

```bash
python3 -B setup/tools/info/020_observar_responsividade_readonly.py \
  --duration-seconds 900 --interval-seconds 10
```

Não usa sudo/Polkit, não instala nem reverte políticas, não executa daemon-reload, não inicia/para/reinicia unidades ou processos e não altera cgroups, controladores ou propriedades.

## Orientação durante a coleta

Use o desktop de forma habitual. É útil que sua rotina normal inclua aplicações comuns e interativas já utilizadas, sem abrir programas ou produzir carga artificial apenas para a medição.

Marcadores voluntários no terminal:
- `0`: normal/responsivo;
- `1`: pequeno atraso;
- `2`: lentidão perceptível;
- `3`: travamento severo;
- `q`: encerrar antes do prazo.

Digite o código e Enter quando desejar registrar a percepção. Texto livre é descartado. Não há captura global de teclado.

## Resultado esperado e limites

Relatório sanitizado: `setup/log/info/024_observar_responsividade_<timestamp>.txt`.

Ele registra amostras por grupos fixos, PSI CPU/memória/I/O, memória/swap, eventos, reclaim/refault e contadores cgroup, com validação de política pré/pós. Os marcadores são percepção global, não identificam uma aplicação e não medem objetivamente FPS/frame time. Coincidência temporal não prova causalidade. Ausência de marcador não prova responsividade perfeita.

## Instrução e bloqueio de novos commits

Após sincronizar o commit final na branch `main`, execute `./NEXT.sh` como usuário normal em terminal interativo. Envie o relatório 024 pelo fluxo normal do repositório. Não faça commits adicionais até analisar o resultado.

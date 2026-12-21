# Registro de andamento 021 — falha na validação host da fase 05 e diagnóstico

**Data:** 21/12/2026  
**Branch-base:** `main`  
**Relatório host:** `005_fase05_validacao_somente_leitura_20261221T225932_689551Z.txt`

## Evidência observada

- Compilação em memória: 46 fontes Python, zero falhas — PASS.
- Suíte: 128 testes, processo encerrou com código 1 — FAIL.
- Fase 05 `--status`: código 1 — FAIL.
- Fase 05 `--dry-run`: código 1 — FAIL.
- O coletor original descartou deliberadamente stdout/stderr; portanto, o relatório não revela a causa.
- O relatório confirma ausência de tentativas de escrita persistente, escrita runtime sysctl, Udev reload/trigger, controle zram, Polkit, install ou rollback.

## Próximo diagnóstico

Adicionado `tools/info/008_diagnosticar_fase05.py`, executado por `NEXT.sh`, e testes específicos. O coletor repete somente a suíte e os dois modos de consulta da fase 05. Em vez de preservar mensagens/tracebacks, registra apenas nomes estáticos de testes reconhecidos por regex restritiva, tipos de exceção e códigos de causa de uma allowlist baseada nas mensagens do preflight.

O relatório será gravado em `log/info/006_fase05_diagnostico_somente_leitura_<timestamp>.txt`. Não há correção automática nem qualquer operação de configuração. A saída desconhecida será classificada como `UNCLASSIFIED_FAILURE` sem reproduzir seu conteúdo.

## Estado e bloqueios

A falha não permite concluir que a política aprovada esteja instalada ou íntegra. A configuração persistente deve continuar intocada; não executar `--install` ou `--rollback` para tentar resolver. A fase 07 permanece bloqueada até revisar o novo relatório. A CI do coletor diagnóstico deverá ser confirmada antes da execução no CachyOS.

---

**Fim do registro 021.**

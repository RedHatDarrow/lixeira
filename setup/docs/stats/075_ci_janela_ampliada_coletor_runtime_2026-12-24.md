# 075 — CI aprovada para a janela ampliada do coletor runtime 016

**Data:** 24/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Commit de implementação:** `08b16d19e545dc4125709966ed3d45c232fffce8`.  
**CI:** #200 (`51626649142`), concluída com sucesso.

## Resultado

- Python 3.12: 471 testes aprovados.
- Python 3.14: 471 testes aprovados.
- `compileall`: PASS.
- Sintaxe dos scripts Bash mantidos: PASS.
- Validação condicional de sintaxe do `NEXT.sh`: PASS.

O teste adicional protege o alvo de 60 segundos e o teste de renderização
confirma que `sample_target_seconds` e `sample_window_ms` são incluídos
no relatório.

## Estado e próximo passo

O coletor 016, seus testes e a documentação estão aprovados. Nenhuma
coleta host foi executada e nenhuma configuração do host foi alterada.
O `NEXT.sh` permanece ausente neste commit documental.

O próximo commit será um handoff isolado com `NEXT.sh`, executando somente
o coletor 016 como usuário normal. A coleta deverá ocorrer durante uso
normal e representativo do desktop, sem criar workloads artificiais ou
iniciar operações apenas para produzir métricas. Depois da publicação do
handoff, não haverá commits adicionais até a sincronização e revisão do
relatório 020.


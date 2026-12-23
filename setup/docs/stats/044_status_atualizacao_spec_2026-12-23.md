# 044 — Atualização da SPEC após a auditoria runtime

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**HEAD de referência:** `19f5bb4f8da0609634e8cef001a2e0827e17e6d2`.  
**Etapa:** saneamento da documentação normativa após a instalação fase 09 e a auditoria runtime.

## Objetivo

Atualizar a documentação corrente para que o estado descrito pela SPEC corresponda às evidências dos relatórios 018, 019 e 020, sem alterar políticas, código de produção ou configurações do host.

## Alterações

- `docs/SPEC.md` passa da versão 2.01 para 2.02.
- Seções 8.3–8.5 passam a registrar a sincronização identity-v3 instalada, os quatro padrões de scope aprovados, a auditoria runtime PASS e os limites ainda existentes de cobertura de scopes/KIO.
- A SPEC deixa de afirmar que o dry-run e a instalação dos quatro padrões ainda estão pendentes.
- A seção 8.4 registra os dois scopes não classificados e a limitação de telemetria por unidade: `cgroup_read_failed=16` sem distinguir `memory.current`, `cpu.stat` e `io.stat`.
- O inventário de componentes atualiza o estado das fases 05, 07 e 08, identifica a sincronização de scopes como fase operacional 09 concluída e mantém a integração de launchers como etapa 10 ainda planejada.
- O plano de continuidade separa as pendências reais: investigação sanitizada dos dois scopes desconhecidos, worker KIO, observação de Ghostty/Firefox, granularidade do coletor e avaliação mais longa de desempenho.
- `docs/README.md` inclui o status 044; `docs/README-python-setup.md` recebe uma síntese do estado atual.

## Estado confirmado usado como referência

- Relatório 018: preflight do catálogo PASS, plano 4 CREATE / 9 KEEP / 1 UPDATE / 0 REMOVE.
- Relatório 019: uma chamada `sync --install`, exit code 0, daemon-reload confirmado, journal COMMITTED e 13 drop-ins EXACT.
- Relatórios 020: duas coletas runtime com `RESULTADO_GLOBAL: PASS`; propriedades de slices, hierarquia MemoryLow, topologia OOMD e unidades reconhecidas alinhadas.
- Status 043: interpretação da evidência runtime e limitações da telemetria por unidade.

## Pendências preservadas

1. Identificar, sem expor nomes/IDs no relatório, os dois scopes não classificados e decidir se são relevantes ao catálogo.
2. Investigar o cgroup/unidade do worker KIO durante uma transferência real do Dolphin.
3. Observar os scopes/unidades criados por Ghostty e Firefox em execução real; não inventar padrões.
4. Melhorar o coletor para informar separadamente o sucesso/falha das leituras de `memory.current`, `cpu.stat` e `io.stat`.
5. Fazer amostragem mais longa e representativa antes de qualquer conclusão de desempenho.
6. Especificar a integração/validação da fase 10 com base em evidência, preservando os launchers nativos.

A chamada externa de autostart do Hyprland permanece fora do escopo gerenciado pelo repositório; os coletores anteriores não verificaram o caminho symlink local.

## Validação e salvaguardas

- Verificações de consistência das substituições documentais: PASS.
- Nenhum código de produção, catálogo TOML, drop-in, unidade ou propriedade systemd foi alterado.
- Nenhum comando foi solicitado ou executado no host.
- `NEXT.sh` permanece ausente.
- A CI do commit documental será verificada após a publicação.

## Próximo passo

Preparar uma coleta read-only, sanitizada e específica para caracterizar scopes não classificados e o worker KIO. Antes de ampliar o catálogo, revisar a identidade/padrão observado e o cgroup efetivo; nenhuma regra genérica deve ser criada apenas para zerar contagens.

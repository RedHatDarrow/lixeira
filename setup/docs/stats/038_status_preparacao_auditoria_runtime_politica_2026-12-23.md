# 038 — Preparação da auditoria de runtime da política de aplicativos

**Data:** 23/12/2026 (America/Sao_Paulo).  
**Base:** `c77a86b0dfe8312de017d88c3e316b52dfb612b5`.

## Objetivo

Coletar evidências pós-instalação antes de decidir qualquer alteração no
catálogo ou no código. O relatório 019 confirmou os 13 drop-ins persistentes,
mas não mediu novamente as propriedades das unidades já carregadas nem o
comportamento dos cgroups sob carga.

## Implementação

- `tools/info/016_auditar_runtime_politica_apps_readonly.py`: consulta
  propriedades dos slices e unidades com `systemctl --user`, topologia com
  `oomctl dump` e arquivos allowlisted do cgroup v2.
- Verifica MemoryLow, CPUWeight/IOWeight, ManagedOOM e a localização dos
  slices; usa o matcher real da fase 08 para unidades catalogadas.
- Agrega memória atual/swap, eventos, PSI, CPU/throttling e I/O por slice.
  Uma janela curta de amostragem mede deltas de contadores.
- Unidades são agregadas por grupo fixo do catálogo; identificadores, PIDs,
  caminhos, nomes de unidade, IDs de dispositivo, argumentos, ambiente e
  saídas brutas não são gravados.
- Novo teste `test_info_collector_016.py` cobre parsers, caminhos cgroup,
  allowlists, classificação e privacidade.

## Limites e segurança

O coletor não executa `phase08 --status`, `--dry-run`, install, rollback ou
recovery. Também não chama daemon-reload, Polkit, sudo, comandos de controle
de unidade ou qualquer operação de escrita nos cgroups. A única escrita é o
relatório sanitizado, privado (0600), em `log/info/`.

A coleta não prova desempenho de longo prazo nem ausência de processos que
não tenham unidade systemd allowlisted. Um resultado PASS valida apenas o
estado observado naquele intervalo. Nenhuma alteração no TOML, nos drop-ins
ou nas políticas instaladas foi feita.

## Validação e próximo passo

A suíte/CI e o handoff host somente leitura ainda serão validados. O
`NEXT.sh` será adicionado somente em um commit final separado, depois da CI.

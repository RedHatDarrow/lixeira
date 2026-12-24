# 079 — Resultado host da auditoria read-only Dolphin/KIO

**Data:** 24/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Coletor:** `tools/info/019_auditar_kio_dolphin_readonly.py`.  
**Relatório:** `log/info/023_auditar_kio_dolphin_20261224T221033_089592Z.txt`.  
**Código do coletor:** CI #207 aprovada; documentação anterior: CI #208 aprovada.

## Resultado da coleta

- Janela-alvo: 60 s; janela efetiva: 60.003 ms; 61 amostras.
- `proc_scan_state=PASS`; nenhum limite de enumeração foi excedido.
- Houve três falhas transitórias ao abrir diretórios de processos, mas nenhuma falha ou dado inválido nas leituras de `stat`, `cgroup` ou `io` dos processos-alvo.
- Dolphin: um processo único, observado em 61/61 amostras; bucket de unidade `DOLPHIN_SCOPE` e cgroup `APP_INTERACTIVE` nas 61 amostras.
- Workers externos KIO: cinco processos únicos, 305 observações; bucket de unidade `DOLPHIN_SERVICE` e cgroup `APP_INTERACTIVE` nas 305 observações.

## I/O observado e limites

Os deltas de armazenamento de Dolphin foram 7.875.588.096 bytes lidos e 7.867.625.472 bytes escritos. Os workers externos registraram zero bytes nos contadores `read_bytes` e `write_bytes` durante a mesma janela. Os deltas de `rchar`/`wchar` são contadores de chamadas de leitura/escrita e não devem ser confundidos com bytes enviados ao armazenamento.

A relação direta de PPID entre workers e o processo Dolphin foi observada em 0/305 amostras. Isso significa apenas que os workers não foram filhos diretos do PID Dolphin observado na mesma amostra; não prova ausência de relação funcional. Os contadores de I/O por papel podem se sobrepor e não devem ser somados. O coletor também não identifica qual operação ou arquivo gerou os deltas, nem separa trabalho KIO local `file://` executado dentro do Dolphin.

## Interpretação para o catálogo

O catálogo já contém o padrão de scope `app-org.kde.dolphin-.scope` e o template de serviço `app-Hyprland-dolphin@.service`, ambos no grupo `interactive`. Os buckets observados confirmam que o processo principal e os workers ficaram em `app-interactive.slice` durante toda a janela. Não há lacuna de mapeamento demonstrada e nenhuma regra adicional foi criada.

A coleta não prova enforcement de `IOWeight=300`; o host ainda não tem mecanismo de controle de I/O ativo. Não foram alterados catálogo, drop-ins, unidades, propriedades systemd, cgroups, controladores, scheduler, IOWeight ou políticas. Nenhum workload foi iniciado, parado ou controlado pelo coletor.

## Encerramento do handoff

O relatório foi sincronizado e revisado. Não há nova coleta ou comando host necessário para concluir esta auditoria; por isso `NEXT.sh` foi removido no commit de encerramento. A atualização documental/catalogal ainda aguarda a CI correspondente a este commit.

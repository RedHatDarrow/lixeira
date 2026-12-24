# 077 — Implementação da auditoria read-only Dolphin/KIO

**Data:** 24/12/2026 (America/Sao_Paulo).  
**Branch:** `main`.  
**Implementação:** `92676c68b49e291188b0ac55a6809a2fff233754`.  
**Correção de parser/testes:** `d6856f7fd28da2d6f6bf1858067a98a1350ebc09`.  
**CI:** #207 (`51634990025`), sucesso.  
**Estado:** código/testes aprovados; documentação preparada; handoff e coleta host pendentes.

## Escopo implementado

- Novo coletor `tools/info/019_auditar_kio_dolphin_readonly.py`.
- Testes dedicados `tests/test_info_collector_019.py`.
- Observação somente leitura de `/proc` por 60 segundos, com intervalo-alvo de um segundo.
- Allowlist exata de processos `dolphin` e `kioworker`, somente no UID atual.
- Leitura limitada a `comm`, `stat`, `cgroup` e `io`.
- Identidade interna PID + `starttime` para não misturar reutilização de PID.
- Buckets fixos de cgroup e unidade; nenhum nome ou caminho dinâmico no relatório.
- Contadores de I/O e deltas separados por papel Dolphin/worker.
- Relatório privado com modo 0600 e prefixo `023_auditar_kio_dolphin_`.

## Semântica e limites

O parser de `/proc/PID/io` exige o formato real `chave: valor` e ignora
chaves futuras não allowlisted. A CI #205 falhou porque o teste carregava
o módulo dinamicamente sem registrá-lo em `sys.modules` (erro de importação
do `dataclass`). A correção de harness em `e6fe0cb` resolveu o import; a
CI #206 então revelou a divergência real de formato do parser e um fixture
cgroup que omitia `app-interactive.slice`. O parser e os fixtures foram
corrigidos no commit `d6856f7`.

A ferramenta não lê `cmdline`, executável, ambiente ou paths da operação.
Os contadores Dolphin e worker não devem ser somados: `/proc/PID/io` pode
incluir I/O de filhos já aguardados pelo pai. KIO local `file://` pode
executar dentro do Dolphin e não aparecer como worker externo. A ausência
de `kioworker` separado não prova ausência de trabalho KIO. PASS global
significa enumeração de /proc completa dentro dos limites, não prova que
uma transferência foi detectada nem que todas as leituras opcionais
passaram.

## Validação automatizada

A CI #207 passou em ambos os ambientes:
- Python 3.12: 486 testes aprovados.
- Python 3.14: 486 testes aprovados.
- `compileall`: PASS.
- Sintaxe dos scripts Bash retidos e validação condicional do `NEXT.sh`: PASS.

## Salvaguardas e próximo passo

Nenhuma coleta host foi executada. Nenhuma transferência, processo, unidade,
cgroup, catálogo, drop-in, IOWeight, controlador ou política foi alterada.
O `NEXT.sh` permanece ausente nesta etapa.

Após a CI documental, será publicado um handoff isolado. A coleta deverá ser
executada durante uma transferência real já iniciada pelo usuário. O
coletor não iniciará nem controlará a transferência; não usar workload
artificial. O relatório deve ser sincronizado e revisado antes de qualquer
alteração no catálogo ou na política.

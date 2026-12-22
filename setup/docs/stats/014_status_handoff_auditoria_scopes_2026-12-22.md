# Status 014 — Handoff final da auditoria de scopes transitórios

**Data:** 22/12/2026  
**Branch:** `main`  
**Base documental:** `78ef4a195f40e7c20dfd02a1e2656880c08f97ec`  
**Coletor:** `tools/info/012_auditar_scopes_transitorios_readonly.py`  
**Testes:** `tests/test_info_collector_012.py`  
**Relatório esperado:** `log/info/013_auditar_scopes_transitorios_<timestamp>.txt`  
**CI:** #105 (`51172357858`) e #106 (`51173191661`), ambas PASS em Python 3.12 e 3.14.  
**Estado:** handoff publicado; coleta host pendente.

## 1. Entrada de execução

O arquivo `NEXT.sh` na raiz do repositório é o último commit antes da execução host. Execute a partir da raiz, como usuário normal:

```bash
./NEXT.sh
```

O script muda para `setup/` e executa somente:

```bash
python3 tools/info/012_auditar_scopes_transitorios_readonly.py
```

## 2. Condições da coleta

Execute na sessão gráfica habitual, com as aplicações que já estiverem abertas. Para observar o scope histórico do Ghostty, use o caminho normal de lançamento via Rofi que originou aquele scope. Não iniciar transferências, workloads artificiais ou aplicações apenas para criar evidência.

Não use sudo e não execute install/rollback, daemon-reload, start/stop/restart, set-property, Polkit ou o runner central. Não edite `data/app-policy.toml`; este passo é apenas observacional.

## 3. Saída e interpretação

O coletor grava relatório sanitizado com modo 0600 em `setup/log/info/013_auditar_scopes_transitorios_<timestamp>.txt`. O relatório contém somente contagens/buckets fixos por família: não grava IDs dinâmicos, PIDs, nomes de scopes, descrições, argumentos, processos, caminhos cgroup ou nomes de unidades não classificados.

A coleta é uma fotografia das unidades atualmente carregadas no gerenciador do usuário. Contagem zero significa apenas que nenhum match estava carregado nesse instante; não prova ausência histórica. Scopes sem regra explícita no catálogo permanecem `UNDECLARED`; divergências são evidência para revisão, não autorização para mudar a política.

## 4. Estado após este commit

As CI #105 e #106 aprovaram os jobs Python 3.12 e 3.14. O código, testes e documentação estão versionados. A coleta host ainda não foi executada. Não fazer novos commits enquanto o relatório não for recebido e analisado. Somente depois da análise será decidido, em etapa separada, se há padrões de scopes que devem ser adicionados ao catálogo.

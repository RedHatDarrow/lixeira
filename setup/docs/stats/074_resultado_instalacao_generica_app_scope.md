# 074 — Resultado da instalação genérica de app-*.scope

**Data:** 30/12/2026. **Branch:** main. **Commit dos relatórios:** cd0701df4e029e39dbbb20e852dffcc28b44ca6a.  
**Relatórios host:**  
- `log/info/018_fase09_preflight_catalogo_scopes_20261230T161929_471056Z.txt`
- `log/info/019_fase09_instalacao_catalogo_scopes_20261230T161930_326339Z.txt`
- `log/info/013_auditar_scopes_transitorios_20261230T161930_469197Z.txt`

## Resultado

O preflight terminou com `RESULTADO_GLOBAL: PASS`. Catálogo e mapeamento foram validados; havia 12 aplicações, quatro exceções explícitas de scope e journal identity-v3 em estado COMMITTED. O plano conferido foi exatamente:

- `CREATE=1`: drop-in genérico `app-.scope.d`;
- `KEEP=12`: drop-ins já gerenciados;
- `UPDATE=1`: manifesto;
- `REMOVE=2`: regras gráficas específicas antigas de Chromium e Vivaldi.

A instalação foi executada uma única vez e terminou com `phase08_install: PASS`, exit code 0 e `daemon-reload` confirmado. A pós-verificação encontrou 13 drop-ins exatos (`EXACT=13, AUSENTE=0, ALTERADO=0`), snapshot PASS e journal COMMITTED. O contador de avisos de unidades carregadas que poderiam exigir reinício foi zero. Nenhuma aplicação foi encerrada ou reiniciada; não houve rollback/recovery manual.

## Auditoria posterior

A auditoria 013 terminou com `RESULTADO_GLOBAL: PASS`. Foram observados sete scopes conhecidos e quatro serviços; os registros allowlisted consultados estavam alinhados com o catálogo.

- Dois scopes `generic_scope` estavam ativos e alinhados ao fallback `app-graphical.slice` / OOM `none`.
- Ghostty, Kitty e Kando permaneceram em `app-interactive.slice` / `avoid`; Kando continua exceção explícita.
- Chromium e Vivaldi observados usavam o fallback gráfico e estavam alinhados.
- `scope_unclassified_total=2` representa outros dois scopes sem família conhecida. Esse contador **não** inclui os dois `generic_scope`. A auditoria 012 não identifica essas unidades individualmente.
- Contagens zero de Dolphin, AppManager, Firefox e Rofi significam apenas que não houve match carregado nesta fotografia; não provam ausência histórica nem ausência de processos sem unidade allowlisted.

Os relatórios não persistiram nomes dinâmicos de unidades, IDs, PIDs, caminhos, ambiente ou saída bruta.

## Próxima etapa

A investigação seguinte é executar o coletor read-only `023_auditar_scopes_process_cgroups_readonly.py`. Ele trata `generic_scope` e scopes sem família conhecida como candidatos à análise de identidade, correlaciona ControlGroup com processos do usuário e registra somente categorias/contagens sanitizadas. A leitura minimizada da assinatura do daemon AppManager pode confirmar apenas seu modo de inicialização, não atividade de download/instalação.

Não repetir a instalação, não executar a prova mutável 002 e não alterar o catálogo por inferência. O próximo handoff isolado chamará somente o coletor 023. A política instalada e as exceções explícitas permanecem inalteradas.

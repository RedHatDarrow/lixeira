# Registro de andamento 035 — diagnóstico sanitizado da suíte host da fase 07

**Data:** 22/12/2026  
**Repositório:** `RedHatDarrow/lixeira`  
**Branch:** `main`  
**Commit-base:** `1a2955f9d9700d2488217e550d9aaf4393b2bb80`  
**Relatório host:** `log/info/007_fase07_auditoria_somente_leitura_20261222T004932_696124Z.txt`  
**Natureza:** refinamento do diagnóstico do coletor; nenhuma política ou configuração do host alterada

## 1. Resultado da coleta corrigida

O relatório de 2026-12-22 00:49:32 UTC confirma que a omissão das variáveis de barramento no coletor 009 foi corrigida:

- compilação em memória: 50 fontes, zero falhas;
- sintaxe Bash da fase 07: PASS;
- catálogo Kando: PASS, grupo `interactive` e destino `app-interactive.slice`;
- os três drop-ins da fase 07: EXACT;
- manifesto Bash: `VALID_COMMITTED`, mas sem device/inode;
- `--dry-run` legado: PASS;
- preflight privado: PASS;
- runtime do user manager, pré-condição OOMD, `memory.low` e `io.weight` ativos: PASS;
- drop-ins de serviço e scope do Kando: EXACT; override legado: MISSING;
- suíte unittest: 173 testes detectados, exit code 1;
- resultado global: FAIL exclusivamente por causa do resultado da suíte.

A CI para o mesmo commit `1a2955f` aprovou compilação e os mesmos 173 testes. Há, portanto, uma diferença entre o ambiente de CI e o CachyOS que ainda não foi explicada. O coletor 009 desta revisão descartava intencionalmente todos os identificadores das falhas e classes de exceção. Não se deve inferir a causa, nem iniciar a migração da fase 07, antes de obter essa informação.

## 2. Mudança diagnóstica

O coletor `tools/info/009_auditar_fase07_readonly.py` passa a resumir as falhas da suíte com os mesmos limites de privacidade já usados pelo coletor 008:

- reconhece somente linhas unittest com identificadores estáticos que satisfaçam uma regex estrita;
- registra no máximo 12 linhas, cada uma contendo tipo (`FAIL`/`ERROR`), identificador completo do teste e classe de exceção;
- mensagens de exceção, conteúdo privado, nomes/path de arquivos, caminhos do HOME e tracebacks nunca são copiados para o relatório;
- falhas adicionais são contadas em `unittest_issues_omitted`;
- se o processo falhar sem um cabeçalho reconhecido, registra apenas `unittest_issue_diagnostic: UNCLASSIFIED`.

Foram adicionados três testes em `tests/test_info_collector_009.py`: extração sanitizada de dois exemplos com classes de exceção diferentes, limite de 12 identificadores e ausência de traceback/caminho privado, e fallback `UNCLASSIFIED` quando não há identificador seguro.

Também foram atualizados `tools/info/README.md`, `log/info/README.md`, `docs/README-python-setup.md` e o índice `docs/README.md`. Não houve mudança normativa, portanto `docs/SPEC.md` permanece na versão atual.

## 3. Segurança e efeitos

O coletor continua executando os testes com stdin fechado, ambiente mínimo, shell desabilitado e timeout. A saída completa permanece apenas em memória durante a extração; o arquivo de relatório contém exclusivamente dados derivados e allowlisted. Nenhuma operação de instalação/rollback, Polkit, escrita em drop-ins, controle runtime, reload/start de unidades ou alteração do zram foi adicionada.

O dry-run legado pode continuar criando/ajustando o diretório privado, gravando log e truncando/recriando o lock após o preflight seguro; isso já estava documentado e não mudou. Nenhuma ação adicional no host ocorreu nesta etapa.

## 4. Validação

A mudança está preparada para CI. A execução automatizada deve confirmar:
- `bash -n NEXT.sh` quando o entrypoint estiver presente;
- sintaxe do script Bash da fase 07;
- compilação de todos os fontes Python;
- suíte completa.

Se o CI passar, a preparação de host deverá reintroduzir `NEXT.sh` em um commit final, após o registro de CI correspondente. Não fazer commits após esse commit de preparação enquanto se aguarda o usuário executar o coletor. A coleta seguinte deverá ser lida antes de qualquer migração da fase 07.

**Estado desta etapa:** código e documentação preparados; CI pendente; validação host diagnóstica pendente.  
**Política funcional da fase 07:** inalterada.  
**Próximo passo:** confirmar CI e então solicitar nova coleta somente leitura para identificar as falhas do unittest no CachyOS.

---

**Fim do registro 035.**

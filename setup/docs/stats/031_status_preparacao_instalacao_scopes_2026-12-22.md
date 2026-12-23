# 031 — Preparação da instalação transacional dos scopes

**Data:** 22/12/2026 (America/Sao_Paulo).  
**Relatório host:** setup/log/info/018_fase09_preflight_catalogo_scopes_20261223T023625_379631Z.txt.  
**Commit que recebeu o relatório:** 7ee32b0fbf7ac0e91d7c0db3b2e98ac82cde4925.  
**CI do commit do relatório:** [workflow #136](https://github.com/RedHatDarrow/lixeira/actions/runs/51229857285), dois jobs concluídos com sucesso (Python 3.12 e 3.14).

## Resultado do preflight

O relatório registrou catálogo válido (11 aplicações, cinco regras de scope), journal identity-v3 COMMITTED, sync --status e sync --dry-run como PASS, snapshot inalterado e plano exato CREATE=4, KEEP=9, UPDATE=1, REMOVE=0. O resultado global foi PASS.

Nenhum drop-in, manifesto, journal, propriedade runtime ou unidade foi alterado pela coleta. A instalação não ocorreu no preflight.

## Preparação do handoff de instalação

Foi preparado o coletor tools/info/015_instalar_catalogo_scopes.py, com testes dedicados. Ele repete o gate de catálogo, contrato do catálogo, status, dry-run, plano e snapshot imediatamente antes de uma única chamada a 08_app_policy.py sync --install. A instalação só é iniciada como usuário normal, em terminal interativo, com diretório runtime do user manager válido.

Após a chamada, o coletor executa apenas sync --status, agrega o estado do journal e a contagem dos drop-ins EXACT, captura snapshot pós-instalação e grava relatório sanitizado setup/log/info/019_fase09_instalacao_catalogo_scopes_<timestamp>.txt. Saídas brutas, caminhos, nomes de unidade, conteúdo, hashes e identificadores dinâmicos não são gravados. A saída da CLI da instalação pode ser mostrada no terminal, mas permanece fora do relatório.

## Salvaguardas e ressalvas

- O coletor nunca chama rollback, recover ou migrate-legacy. A fase 08 mantém sua própria compensação transacional interna se a aplicação falhar.
- sync --install solicita daemon-reload ao gerenciador systemd do usuário e valida as unidades carregadas.
- Unidades já carregadas antes da sincronização podem conservar propriedades antigas; a fase 08 emite avisos para essas unidades. Reiniciar os aplicativos afetados aplica a política às novas instâncias. O relatório registra somente a contagem desses avisos.
- KIO permanece não identificado; Ghostty e Firefox seguem sem novas regras.
- O NEXT.sh do preflight foi consumido e removido deste commit. Nenhum comando host de instalação foi executado nesta etapa.

**Estado:** implementação e testes preparados; CI pendente. A publicação do próximo NEXT.sh ocorrerá somente após a CI aprovada e será o último commit antes da execução host.

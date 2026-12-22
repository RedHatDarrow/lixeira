# Status 019 — Correção do coletor de diagnóstico 013 e novo handoff

**Data:** 22/12/2026  
**Branch:** main  
**Commit de correção:** 66213e1b1e12676dabe809ee26f5d002e6b6227c  
**CI de correção:** workflow #115 (run 51201916606), PASS em Python 3.12 e 3.14.  
**Estado:** código corrigido e validado; handoff read-only republicado; coleta host pendente.

## 1. Falha observada

A execução de `./NEXT.sh` terminou com:

```text
ERRO: diagnóstico não concluído (AttributeError).
```

A revisão comparativa do coletor 013 com `010_auditar_fase08_readonly.py` identificou a causa exata: o coletor chamava `BASE.inspect_private_files()`, mas essa função não existe na API do módulo 010. Ocorreu antes das invocações `sync --status` e `sync --dry-run`; portanto nenhum dos dois comandos foi iniciado e nenhum relatório 015 foi criado.

A execução não alterou catálogo, drop-ins, manifesto, journals, unidades systemd ou outras configurações do host. A causa não estava no estado privado observado, mas numa referência incorreta entre módulos do próprio coletor.

## 2. Correção implementada

O coletor 013 agora implementa a classificação dos arquivos privados localmente. Para o manifesto, o journal legado e o journal identity-v3, usa apenas `lstat` e verifica:
- arquivo regular;
- owner do usuário atual;
- modo exato 0600;
- link count igual a 1;
- tamanho dentro do limite definido pelo coletor-base.

Symlinks, objetos ausentes, falhas de leitura de metadados e metadados inseguros recebem códigos estáticos. O helper não abre, lê, registra ou calcula hash do conteúdo dos arquivos. A função inexistente `BASE.inspect_private_files()` deixou de ser chamada.

Foram adicionados quatro testes para classificação de ausência/metadados, symlink, hardlink e disponibilidade da API externa necessária. A suíte focada passou integrada à suíte completa.

## 3. Validação

A CI #115 (run 51201916606) passou em ambos os jobs:
- Python 3.12: compilação PASS; 365 testes PASS;
- Python 3.14: compilação PASS; 365 testes PASS.

A verificação da sintaxe de `NEXT.sh` também passou no commit de correção quando o arquivo estava ausente (etapa condicional). O handoff atual recoloca `NEXT.sh` como último commit e aponta exclusivamente para o coletor corrigido.

## 4. Próxima ação e limites

Executar `./NEXT.sh` na raiz do repositório, como usuário normal, sem `sudo`.

A coleta:
- verifica estado privado, schema, exatidão legada, identidades e plano transacional por `dry_run()`;
- executa apenas `sync --status` e `sync --dry-run`, quando o preflight permitir;
- grava relatório sanitizado `setup/log/info/015_fase08_diagnostico_falha_migracao_<timestamp>.txt`.

Não executar `sync --migrate-legacy`, `--install`, `--rollback` ou `recover`; não digitar frase de confirmação; não editar `data/app-policy.toml`. Mesmo um resultado PASS só permite revisar o estado antes de um handoff mutável separado. A causa histórica da tentativa 014 continua desconhecida.

# Status 007 — Fase 08: resultado da inspeção de metadados e correção delimitada

**Data:** 22/12/2026  
**Branch:** `main`  
**HEAD do relatório:** `fa9219e814816aee5581871e4669d14254c9a359`  
**Relatório:** `log/info/011_fase08_metadados_privados_20261222T203420_419088Z.txt`  
**CI do relatório:** workflow #97 (`51164256030`), 325 testes PASS em Python 3.12 e 325 em Python 3.14.

## Evidência

- 63 fontes Python compiladas, sem falhas.
- 325 testes PASS no Python 3.14.10.
- Ancestry privada: PASS.
- Owner do diretório de estado: EXPECTED.
- Modo do diretório: OTHER, diferente do contrato exato 0700.
- `manifest.json`: metadados PASS.
- `identity-transaction.json`: ABSENT.
- `last-transaction.json`: metadados PASS.
- Snapshot antes/depois: PASS.
- Nenhum conteúdo/hash foi lido; nenhuma permissão ou configuração foi alterada.

## Interpretação

A divergência do diretório pode ser tratada de forma isolada: os arquivos privados existentes já atendem à classificação esperada de tipo/owner/modo/link count/tamanho, e a ancestry não apresenta bloqueio. O journal identity-v3 está ausente; o estado é legado e deve continuar somente leitura/no-op exato, sem conversão implícita.

## Decisão

Preparar uma ferramenta pontual idempotente que altere somente o modo do diretório para 0700, e apenas depois de repetir todas as pré-condições. A ferramenta deve usar DirectoryChain/no-follow e fchmod no descritor, preservar owner/grupo/inode e comparar metadados dos arquivos privados antes/depois. Se qualquer pré-condição mudar, deve abortar sem corrigir. Depois, uma segunda etapa executa o coletor 010 para verificar status/dry-run.

Nenhum install, rollback, chown, operação systemd, Polkit ou sudo será executado. A CI da ferramenta de manutenção é obrigatória antes do handoff host.

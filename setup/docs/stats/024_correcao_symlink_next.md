# Correção do preflight do NEXT.sh — symlink PROJETO

**Data:** 29/12/2026  
**Handoff anterior:** `56df54238a6eb35e725fb479135aa0874019df7d`  
**Coleta host:** não iniciada.

## Causa

O usuário executou `./NEXT.sh` e recebeu:

    ERRO: o symlink PROJETO não aponta para setup/.

A inspeção da árvore Git confirmou que `PROJETO` é um symlink (modo Git `120000`) cujo conteúdo/destino literal é `setup`, sem barra final. O preflight comparava a saída bruta de `readlink` com a string `setup/`, portanto rejeitava o link correto por diferença de grafia.

## Correção

O NEXT.sh deixa de comparar strings. Depois de confirmar que `PROJETO` é symlink e que `setup/` é diretório real (não symlink), resolve ambos os caminhos usando `realpath -e` e exige igualdade dos caminhos canônicos. Isso aceita `setup`, `setup/`, `./setup` ou outro alvo que realmente resolva para o diretório esperado, mas não aceita que o symlink aponte para outro local.

## Efeito

A execução anterior parou no preflight. O coletor 023 não foi chamado, nenhum relatório 027 foi criado por essa tentativa e nenhuma unidade, processo, cgroup, política ou arquivo do host foi alterado.

## Próximo passo

Validar a sintaxe do NEXT.sh na CI e publicar este arquivo como último commit do novo handoff. Depois da atualização do clone, repetir `./NEXT.sh` como usuário normal, em terminal TTY e sem sudo. O coletor continua sendo a única ação host autorizada; não publicar outros commits enquanto o novo relatório 027 estiver pendente.

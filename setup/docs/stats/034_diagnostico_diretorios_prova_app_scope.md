# Diagnóstico read-only dos diretórios da prova app-.scope

**Data:** 29/12/2026  
**Relatório:** \`028_validar_dropin_generico_app_scope_20261229T180311_397382Z.txt\`.  
**Base:** \`main\`, commit \`152ee866d9721286181b11e9601b1ef9777b9acb\`.

O relatório 028 terminou em BLOCKED por \`PROBE_DIRECTORY_NOT_EMPTY\`. Nenhum scope/drop-in temporário foi criado, nenhum daemon-reload ocorreu e a limpeza ficou NOT_REQUIRED. Como o relatório não identifica a categoria ocupada, não é seguro apagar ou alterar qualquer conteúdo.

Foi preparado o coletor read-only \`tools/info/024_inspecionar_diretorios_probe_app_scope.py\`. Ele classifica os quatro diretórios fixos e agrega diretórios dinâmicos que seguem o padrão aleatório conhecido; verifica somente por metadados os dois arquivos-alvo e grava estados/contagens no relatório 029. Não registra nomes, paths, conteúdo, UID, ambiente ou processos e não altera o host.

Após CI, o NEXT.sh isolado executará somente esse coletor. O relatório 029 será revisado antes de qualquer nova tentativa da prova de mutação. Não remover conteúdo desconhecido.

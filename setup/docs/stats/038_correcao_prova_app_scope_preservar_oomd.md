# 038 — Correção da prova app-.scope com preservação do OOMD

**Data:** 29/12/2026  
**Commit de implementação:** `f7a70c0cfaf296d290e9a389f5cb70985676fbbd`  
**CI:** [#52606206096 — Validate setup project](https://github.com/RedHatDarrow/lixeira/actions/runs/52606206096)

## Evidência reconciliada

O relatório sanitizado `log/info/029_inspecionar_diretorios_probe_app_scope_20261229T191827_972414Z.txt` foi coletado em 29/12/2026 às 19:18:27 UTC e terminou com `RESULTADO_GLOBAL: PASS`. Ele registrou `app-.scope.d` como `NONEMPTY`, com uma entrada, enquanto o arquivo temporário esperado pela prova estava ausente. Por privacidade, o relatório não registrou nome ou conteúdo da entrada e, isoladamente, não permite identificá-la.

A revisão da fase 06 confirmou que `06_oomd_tuning.py` gerencia legitimamente `app-.scope.d/10-desktop-oomd-defaults.conf`, cujo conteúdo-fonte é `SCOPE_CONTENT`. Esse arquivo não pertence à prova temporária e não pode ser removido, substituído ou incluído na limpeza.

## Implementação

A ferramenta `tools/maintenance/002_validar_dropin_app_scope.py` agora trata `app-.scope.d` separadamente dos diretórios temporários comuns:

- aceita o diretório ausente, vazio ou contendo exclusivamente o drop-in OOMD esperado;
- aceita o arquivo OOMD somente se for regular, do UID atual, com link count 1 e conteúdo byte a byte idêntico a `SCOPE_CONTENT` da fase 06;
- captura em memória device/inode, owner/group/mode/size/link count e SHA-256, sem gravar nomes, paths, conteúdo ou hash no relatório;
- permite apenas o drop-in genérico temporário da prova como entrada adicional durante o teste;
- revalida identidade e conteúdo após o primeiro `daemon-reload` e depois da remoção dos artefatos e do reload final;
- mantém bloqueio fail-closed para entradas desconhecidas, symlinks, conteúdo divergente, colisões e mudanças de identidade.

A prova continua sem modificar o catálogo ou instalar política persistente. A remoção continua limitada aos objetos temporários criados pela própria execução, validados por device/inode.

A SPEC foi atualizada para formalizar a coexistência obrigatória com a fase 06, e o README de manutenção descreve a exceção e os respectivos gates.

## Validação automatizada

CI #52606206096 concluída com sucesso:

- Python 3.12: **556 testes aprovados**.
- Python 3.14: **556 testes aprovados**.
- `compileall`, sintaxe dos scripts Bash e validação sintática de `NEXT.sh`: aprovados.

Cinco testes novos cobrem a paridade entre o conteúdo incorporado na prova e `SCOPE_CONTENT` da fase 06, a aceitação apenas do drop-in gerenciado, a recusa de entradas/conteúdo inesperados, a detecção de substituição de inode e a restauração da ausência original do diretório.

## Estado e próximo passo

Nenhuma prova mutável foi executada no host durante esta etapa. Nenhum drop-in, unidade, serviço, cgroup, catálogo ou política do sistema foi alterado.

**Próxima etapa:** publicar `NEXT.sh` como último commit, chamando somente `002_validar_dropin_app_scope.py`. A execução manual do handoff autoriza a prova temporária delimitada. Revisar o relatório 028 resultante antes de ativar qualquer regra genérica para `app-*.scope`.
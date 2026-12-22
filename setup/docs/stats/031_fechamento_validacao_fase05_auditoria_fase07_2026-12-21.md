# Registro de andamento 031 — validação final da fase 05 e auditoria de segurança da fase 07

**Data:** 21/12/2026  
**Branch-base:** main  
**HEAD-base:** 4ca6655d036ef909f2e0f53838d74f5defed2eb2  
**CI do HEAD-base:** run 50930184684, job 157220278266, success  
**Validação host da fase 05:** PASS  
**Auditoria host da fase 07:** pendente

## 1. Revisão dos relatórios repetidos da fase 05

O usuário executou novamente o NEXT.sh e sincronizou mais de um arquivo 006_fase05_diagnostico_somente_leitura_*.txt. Os relatórios são evidências de execuções distintas e foram preservados; não foram apagados, renomeados ou sobrescritos.

A comparação pela hora interna de coleta em UTC identificou:

- 006_fase05_diagnostico_somente_leitura_20261221T234732_471317Z.txt: 153 testes, mas 14 erros; --status e --dry-run PASS. Resultado global FAIL. Trata-se de execução intermediária.
- 006_fase05_diagnostico_somente_leitura_20261221T235644_797858Z.txt: 153 testes PASS, nenhum erro, root_journal_format=LEGACY_FORMAT_2_VALID_COMMITTED, --status PASS e --dry-run PASS. Resultado global PASS.

A segunda coleta é a mais recente e válida. Os relatórios mais antigos continuam preservados como histórico; o timestamp, e não a ordem lexicográfica de nomes ou o número de arquivos, é usado para distinguir cada tentativa.

## 2. Encerramento da validação somente leitura da fase 05

A compatibilidade do journal Bash FORMAT=2 foi confirmada no host. A fase Python reconhece o esquema legado estrito sem converter ou regravar o journal e os modos --status/--dry-run concluem com sucesso após validar os arquivos e a política atuais.

O rollback do journal legado permanece intencionalmente bloqueado: esse formato não guarda device/inode e não permite provar a identidade do objeto atualmente presente nos caminhos. Não limpar, converter ou apagar esse journal como parte desta etapa. A validação não executou install, rollback, Polkit, escrita sysctl runtime, ação/reload Udev, controle do zram ou reinicialização.

A CI do HEAD-base 4ca6655 também foi revisada: run 50930184684, job 157220278266, success; bash -n NEXT.sh, compileall e 153 testes, OK. Esta evidência precede as alterações da etapa atual e não substitui a CI do novo coletor 009.

## 3. Auditoria estática inicial da fase 07

A política aprovada continua inalterada:

- app.slice: MemoryLow=2G;
- app-graphical.slice: MemoryLow=1G;
- app-interactive.slice: MemoryLow=1G, CPUWeight=300, IOWeight=300.

A fase 07 não classifica nem move aplicações. O catálogo da fase 08 permanece como fonte de verdade; ele classifica Kando no grupo interactive, em app-interactive.slice. Comentários e mensagens no Bash que dizem app-graphical.slice estão obsoletos.

Foram identificados bloqueios de segurança na implementação Bash existente:

1. O manifesto FORMAT=2 registra estado, flags CREATE/KEEP e hashes dos três payloads, mas não registra device/inode. A rotina de limpeza e o rollback comparam conteúdo. Um arquivo externo que substitua o objeto original com bytes idênticos pode ser confundido com o arquivo criado pela transação.
2. O modo --status pode retornar código zero mesmo quando a exibição/checagem efetiva registra falha; não é uma prova confiável isoladamente.
3. O --dry-run cria/chmod o diretório privado de estado, grava o log e abre/trunca o arquivo de lock antes de concluir o preflight. Não altera drop-ins do sistema nem recarrega/inicia unidades, mas esses efeitos privados locais precisam ser reconhecidos e protegidos.
4. A validação de conteúdo dos arquivos não comprova a identidade de inode, nem deve ser usada como base de rollback.

Nenhum --install ou --rollback foi executado durante esta auditoria. A fase 07 não deve ser migrada nem aplicada no host antes de registrar o estado real e projetar a compatibilidade segura com o manifesto legado.

## 4. Coletor 009 e próxima validação

Criado tools/info/009_auditar_fase07_readonly.py, com relatório sanitizado log/info/007_fase07_auditoria_somente_leitura_<timestamp>.txt, e testes dedicados em tests/test_info_collector_009.py.

A coleta reúne:
- compilação Python em memória, suíte completa e bash -n do Bash legado;
- validação do grupo Kando no catálogo;
- inspeção, sem conteúdo ou caminhos, dos três drop-ins da fase 07, manifesto legado e drop-ins Kando;
- propriedades systemd de slices, valores cgroup memory.low e io.weight, e pré-condições OOMD da fase 06;
- --dry-run legado apenas se o caminho privado de estado, log e lock não contiver symlinks e seus tipos, ownership e modos forem seguros. Se houver qualquer divergência, o script é ignorado e a causa recebe código sanitizado.

O dry-run pode criar o diretório privado de estado, gravar o log e truncar/recriar o lock. Não escreve configuração persistente, não altera recursos runtime do systemd, não chama sudo/Polkit, não executa install/rollback e não faz daemon-reload/start.

O NEXT.sh aponta agora para o coletor 009 e permanece na raiz porque a execução host ainda está pendente. Após a CI aprovar, sincronizar main e executar bash NEXT.sh como usuário normal. Não executar manualmente 07_app_memory_slices.sh --install nem --rollback.

## 5. Continuidade

Com a validação da fase 05 concluída, a fase 07 está liberada para auditoria, mas não para instalação ou rollback. Depois de revisar o relatório 007, migrar o componente para Python usando a transação compartilhada, preservação de KEEP, manifesto com identidade e um caminho de compatibilidade legado que não invente inode. Manter os valores de política e a classificação do catálogo sem alterações.

---

**Fim do registro 031.**

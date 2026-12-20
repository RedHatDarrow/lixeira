# 021 — Validação do host real e higiene dos logs da fase 06

**Data:** 19/12/2026  
**Estado:** diagnóstico real da fase 06 aprovado; correção de logging implementada; suíte completa e UID externo aguardam a coleta 002.

## 1. Evidência utilizada

Relatório: `log/migration/001_estado_cachyos_fase06.txt`.

O relatório foi gerado no CachyOS com UID 1000, Python 3.14.10, kernel 7.3.9-1-cachyos e systemd 262.2. O gerenciador system e o gerenciador user estavam em execução; `systemd-oomd` estava ativo.

## 2. Resultado da fase 06

Os comandos `06_oomd_tuning.py --status` e `06_oomd_tuning.py --dry-run` retornaram código 0.

- Os três drop-ins gerenciados foram classificados como `KEEP`.
- O monitor de pressão da árvore do UID 1000 está somente em `app.slice`, com limite 60% por 10 segundos.
- Não há monitor de swap dentro da árvore do UID 1000.
- Os ancestrais do gerenciador system permanecem `ManagedOOMSwap=auto` e `ManagedOOMMemoryPressure=auto`.
- Os valores de `MemoryLow` registrados nas slices do usuário, além de `CPUWeight=500` em `session.slice` e `CPUWeight=300`/`IOWeight=300` em `app-interactive.slice`, correspondem ao estado aprovado nos registros anteriores.

**Decisão:** não reinstalar nem alterar a política da fase 06. O diagnóstico real confirmou a política efetiva sem modificar configurações.

## 3. Pontos que não invalidam a fase 06

### 3.1 UID externo no dump global do OOMD

O `oomctl dump` global lista caminhos monitorados de swap sob `user-60578.slice`. Esses caminhos ficam fora da árvore do UID 1000 e, por isso, não violam a verificação específica da fase 06 para o usuário atual.

Ainda não foi determinado se o UID 60578 corresponde a uma conta dinâmica/serviço, sessão ativa ou referência residual. A coleta 002 verificará a conta, as unidades carregadas, a existência real dos cgroups e os caminhos exatos citados pelo OOMD. Não remover nem alterar esses monitores antes dessa identificação.

### 3.2 Scopes de aplicativos

Na captura atual:

- Kando está em `app-interactive.slice`, com `ManagedOOMPreference=avoid`.
- Vivaldi e Dolphin aparecem em scopes sob `app.slice`, com `ManagedOOMPreference=none`.
- Desktop Plus também aparece em scope sob `app.slice`.

Essas observações pertencem à futura revisão da classificação de unidades da fase 08/catálogo de aplicativos. Não alterar a fase 06 nem mudar classificações nesta etapa.

## 4. Correção de segurança nos logs

A validação da fase 06 chamava `systemctl --user show-environment`. Como o `CommandRunner` registra stdout integralmente, isso colocou 84 variáveis do ambiente da sessão no relatório 001.

A inspeção dos nomes das variáveis não encontrou nomes tipicamente associados a credenciais, mas despejar o ambiente completo é desnecessário e deve ser evitado, especialmente porque o repositório é público.

Correção implementada no commit `21dab9fdf7f03390d24472a9a4df7f01a17c168e`:

- removida a chamada `show_environment()`;
- removido o método que permitia despejar o ambiente completo;
- o preflight agora consulta somente `ControlGroup` de `-.slice`, verificando que o gerenciador do usuário responde e tem raiz válida;
- adicionado teste unitário para esse contrato.

O relatório 001 permanece como evidência histórica da coleta original; os próximos coletores não devem reproduzir essa saída.

## 5. Próxima validação

Executar `tools/migration/002_validar_base_python_e_oomd.py`.

Essa coleta deve confirmar:

1. compilação sintática em memória dos módulos, etapas e testes;
2. resultado da suíte `unittest` no host real;
3. ajuda dos CLIs `setup.py` e `06_oomd_tuning.py`;
4. novos resultados `--status` e `--dry-run` sem despejar variáveis de ambiente;
5. identificação do UID 60578 e estado dos cgroups externos listados pelo OOMD.

Até que essa coleta seja analisada, a fundação Python não deve ser considerada aprovada para iniciar migrações em lote. Nenhuma política do sistema foi alterada nesta etapa.

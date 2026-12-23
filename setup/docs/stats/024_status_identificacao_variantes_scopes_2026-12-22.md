# 024 — Identificação sanitizada das variantes de scopes

**Data:** 22/12/2026 (America/Sao_Paulo).  
**Commit-base:** `44e331c1ae4e732c4463086dfdc40c06c679bd89`.

## Evidência que motivou a revisão

O relatório host `log/info/013_auditar_scopes_transitorios_20261222T215216_217743Z.txt` continua sendo uma fotografia válida do instante da coleta. Ele registrou um scope Chromium, mas o coletor agrupava quatro padrões possíveis sob a mesma família e descartava qual padrão havia correspondido. Isso impedia confirmar qual identidade concreta deveria ser considerada em uma futura regra específica.

A fotografia também não confirma um worker KIO. O coletor trabalha com unidades systemd do usuário, e ausência de unidade allowlisted não prova ausência de processo/worker.

## Alterações desta etapa

- O coletor 012 passa a classificar as quatro variantes de scope Chromium, duas variantes de scope Firefox e dois templates de serviço Firefox por códigos estáticos.
- O relatório acrescenta apenas distribuições agregadas dos códigos; a parte dinâmica do nome nunca é gravada.
- Erros de correspondência ficam em `UNCLASSIFIED`; outras famílias continuam com o comportamento existente.
- Os testes cobrem cada variante, preservação da classificação de família, distribuição agregada e ausência de IDs/nome dinâmico no relatório.
- A documentação esclarece explicitamente que KIO não é identificado por esta auditoria e que não existe varredura de processos.

## Limites e estado

- `data/app-policy.toml` permanece inalterado.
- Nenhum drop-in, slice, propriedade runtime ou unidade foi alterado.
- Nenhum comando foi executado no host; `NEXT.sh` permanece ausente nesta etapa.
- A variante Chromium da fotografia antiga continua desconhecida; a coleta nova ainda não foi realizada.
- Não cadastrar regras para Kitty, Vivaldi, Chromium, Dolphin ou Ghostty a partir da fotografia anterior ou de nomes hipotéticos.
- A CI da alteração e o handoff read-only são as próximas ações. KIO permanece em aberto e exige evidência específica separada.

## Próxima etapa

Aprovar a CI do coletor revisado; em seguida, preparar o handoff final que executará apenas esse coletor como usuário normal. Nenhuma outra operação de host fará parte do handoff.

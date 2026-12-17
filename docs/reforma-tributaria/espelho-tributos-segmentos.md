# Espelho de tributos ERP → EDRAS — todos os segmentos (17/12/2026)

Correção do recebimento do espelho para **todos** os segmentos, não só
Assados/açougue. Implementação: `services/reforma_tributaria.py`
(sanitizador + mapa), `routes/routes_ponte_erp.py` (achado + JSON do
diagnóstico), `routes/routes_consultoria.py` (fim do default açougue),
`static/admin.html` (valores no diagnóstico e nas movimentações).

## Contrato recebido do LcA-ERP (bloco `tributos`)

Plano: `normativa`, `competencia`, `regime`, `segmento` (slug dos 17 ou
`null`), `segmento_publicado`, `cnae`, `aviso_contador`,
`total_antiga_recolher`, `total_nova_recolher`, `total_nova_destaque`,
aliases `total_antiga`/`total_nova` (= a recolher), `icms`, `iss`, `pis`,
`cofins`, `ibs`, `cbs`, possivelmente `icms_residual`/`iss_residual`, e o
detalhe aninhado `antiga`/`nova` preservado.

O sanitizador aceita plano **e** aninhado: achata `antiga`/`nova`
(inclusive `antiga.breakdown`, `antiga.valor_imposto`,
`nova.valores.{cbs,ibs,destaque_total}`, `nova.valor_recolher`) para os
mesmos campos planos — plano explícito vence, aninhado preenche o que
falta — e devolve o detalhe sanitizado em `antiga`/`nova`. Número
inválido/vazio/negativo fica **ausente** (nunca 0 inventado); 0 informado
é mantido e conta como valor real. Campo fora da whitelist é descartado.

Saída: `tributos_reforma` no JSON de `GET /api/ponte-erp/diagnostico`
(null honesto sem valores) e de `GET /api/ponte-erp/movimentacoes`, com
`setor_codigo` mapeado, `setor_definido`, `benchmark_disponivel` e
`aviso_setor` quando neutro/aproximado. O achado da Reforma só existe com
número real e traz os números (antiga a recolher × nova a recolher × nova
em destaque, destaque ≠ a recolher); sem valor, nada afirma espelho.

## Mapa 17 segmentos do ERP → 20 setores de benchmark do EDRAS

Setores EDRAS (seed): ALIM_ASSADOS, ALIM_PANIF, ALIM_REST, VAR_MERC,
VAR_FARM, VAR_MODA, VAR_MATCONST, VAR_PET, VAR_AUTO, ECOM_COSM,
SERV_SAUDE, SERV_FIN, SERV_TI, SERV_LOG, SERV_MANUT, SERV_EDUC,
IND_ALIM, IND_METAL, ATAC_DIST, AGR_INSM.

| Segmento ERP | Setor EDRAS (`setor_codigo`) | Qualidade |
|---|---|---|
| acougue | ALIM_ASSADOS | exato |
| mercearia | VAR_MERC | exato |
| mercado (legado → mercearia) | VAR_MERC | exato |
| padaria | ALIM_PANIF | exato |
| restaurante | ALIM_REST | exato |
| pizzaria | ALIM_REST | aproximado (restaurante/delivery) |
| vestuario | VAR_MODA | exato |
| autopecas | VAR_AUTO | exato |
| farmacia | VAR_FARM | exato |
| moveis | IND_METAL | aproximado (marcenaria sob medida) |
| hospital | SERV_SAUDE | aproximado (clínica médica) |
| papelaria | SEM_SETOR | sem equivalente — benchmark ausente |
| eletronicos | SEM_SETOR | sem equivalente — benchmark ausente |
| seguranca_corporativa | SEM_SETOR | sem equivalente — benchmark ausente |
| igrejas | SEM_SETOR | sem equivalente — benchmark ausente |
| condominios | SEM_SETOR | sem equivalente — benchmark ausente |
| imobiliaria | SEM_SETOR | sem equivalente — benchmark ausente |
| geral | SEM_SETOR | sem equivalente específico — neutro |
| sem segmento / desconhecido | SEM_SETOR | neutro + aviso honesto |

Regra: empresa sem setor **não** cai em ALIM_ASSADOS. Só `acougue` mapeia
para lá. Sem equivalente não finge outro setor: `SEM_SETOR`, benchmark
ausente e `aviso_setor` explicando. Ao gravar empresa a partir de
segmento (cadastro SaaS e criação de conta do planejamento),
`empresas.setor_codigo` recebe o código mapeado/neutro, nunca o texto
livre. A consultoria resolve o setor gravado pelo mesmo mapa (slug
legado vira setor; vazio/desconhecido vira SEM_SETOR).

## CBS 10,4%

Mantida parametrizada como estava, sem cravar nova nem mudar valor:
`services/reforma_tributaria.py`, `PARAMETROS[2027]["cbs_pct"] = 10.4`,
`PARAMETROS[2028]["cbs_pct"] = 10.4` e o retorno 2029+ de
`parametros_ano()` (`"cbs_pct": 10.4`, com `"parametrizado": True` /
confirmar com contador).

## Testes

`scripts/teste_espelho_tributos_segmentos.py`: plano/aninhado/vazio/
inválido, matriz dos 17 segmentos + sem segmento + `mercado` (setor
esperado, nenhum caindo em ALIM_ASSADOS indevidamente), achado sem valor
não afirma espelho, achado com valor traz os números, JSON do diagnóstico
inclui `tributos_reforma`, front exibe antiga/nova recolher/destaque.

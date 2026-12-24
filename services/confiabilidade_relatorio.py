"""Confiabilidade do relatório 360° — Bronze / Prata / Ouro validado.

Regra de Leandro (22/12/2026): o nível calculado pelas fontes NÃO vira
selo sozinho. Prata/Ouro só são o nível efetivo depois de (1) termo LGPD
novo e específico daquela elevação, aceito pelo próprio titular/empresa,
e (2) validação do administrador no Console ADM. Antes disso o relatório
mostra o nível efetivo anterior e a pendência, sem selo falso.

Fontes reais consideradas (nada inventado):
- extrato/Open Finance, investimentos/corretoras, Imposto de Renda,
  imóvel, veículo, recebíveis, relatórios/lançamentos e planejamento
  (financeiro, fiscal, sucessão e metas), quando existirem registros.
- Documento anexado = comprovado; cadastro sem documento = informado;
  ausência = não conectado/a confirmar.

Critério calculado:
- OURO: extrato comprovado/conectado + IR comprovado + investimentos
  comprovados ou com instituição + relatórios/planejamento real +
  patrimônio comprovado (imóvel ou veículo). Recebíveis comprovados
  entram detalhados quando existirem, mas não são exigidos de quem não
  tem recebíveis (PF sem agenda não fica impossibilitada de ser Ouro).
- PRATA: extrato comprovado/conectado ou investimentos comprovados.
- BRONZE: o resto (relatório simples, sem conexões validadas).

Persistência própria criada no primeiro uso (padrão do projeto) e
espelhada em sql/16-confiabilidade-relatorio.sql.
"""
import hashlib
import json
import re
import unicodedata
from datetime import date, datetime, timezone
from decimal import Decimal

NIVEIS = ("BRONZE", "PRATA", "OURO")
ORDEM = {n: i for i, n in enumerate(NIVEIS)}
ROTULOS = {"BRONZE": "Bronze", "PRATA": "Prata", "OURO": "Ouro"}
CORES = {"BRONZE": "#cd7f32", "PRATA": "#8a94a6", "OURO": "#d4af37"}
MEDALHAS = {"BRONZE": "🥉", "PRATA": "🥈", "OURO": "🥇"}

TERMO_VERSAO = "2026-12-22.1"
TERMO_TEXTO = (
    "Termo LGPD de elevação do nível de confiabilidade do relatório "
    "EDRAS 360°. Ao aceitar, o titular/representante legal autoriza a "
    "LcAdvisory/EDRAS 360° a tratar as fontes e documentos apresentados "
    "para esta elevação (extrato bancário/Open Finance, Imposto de "
    "Renda, investimentos, imóvel, veículo, recebíveis, relatórios e "
    "planejamentos, quando existirem), validar o nível de confiabilidade "
    "e permitir a consulta do relatório e das cópias de comprovação por "
    "terceiros indicados pelo titular ou parceiros autorizados, somente "
    "para análise de crédito, risco, investimento e governança. Este "
    "aceite é específico desta elevação e não substitui nem amplia "
    "consentimentos anteriores para outras finalidades. O titular pode "
    "revogar autorizações futuras pelos canais do EDRAS; a revogação não "
    "apaga registros de auditoria já gerados nem relatórios já emitidos."
)

ITENS_DEF = (
    ("extrato_bancario", "Extrato bancário / Open Finance"),
    ("investimentos", "Investimentos / corretoras"),
    ("imposto_renda", "Imposto de Renda"),
    ("imovel", "Comprovação de imóvel"),
    ("veiculo", "Comprovação de veículo"),
    ("recebiveis", "Recebíveis enviados / agenda"),
    ("relatorios_empresa", "Relatórios / lançamentos da empresa"),
    ("planejamento", "Planejamento financeiro, fiscal, sucessão e metas"),
)

DDL = """
CREATE TABLE IF NOT EXISTS public.confiabilidade_niveis (
    escopo_tipo TEXT NOT NULL,
    escopo_id TEXT NOT NULL,
    empresa_id TEXT NULL,
    cliente_id BIGINT NULL,
    nivel_efetivo TEXT NOT NULL DEFAULT 'BRONZE',
    validado_por TEXT NULL,
    validado_em TIMESTAMPTZ NULL,
    protocolo_termo TEXT NULL,
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (escopo_tipo, escopo_id)
);
CREATE TABLE IF NOT EXISTS public.confiabilidade_elevacoes (
    id BIGSERIAL PRIMARY KEY,
    escopo_tipo TEXT NOT NULL,
    escopo_id TEXT NOT NULL,
    empresa_id TEXT NULL,
    cliente_id BIGINT NULL,
    nome TEXT NULL,
    tipo_pessoa TEXT NULL,
    documento_mascarado TEXT NULL,
    nivel_atual TEXT NOT NULL,
    nivel_pretendido TEXT NOT NULL,
    status TEXT NOT NULL,
    itens_json TEXT NOT NULL DEFAULT '[]',
    termo_versao TEXT NULL,
    termo_hash TEXT NULL,
    protocolo TEXT NULL,
    aceito_por TEXT NULL,
    aceito_em TIMESTAMPTZ NULL,
    decidido_por TEXT NULL,
    decidido_em TIMESTAMPTZ NULL,
    motivo_recusa TEXT NULL,
    aviso_json TEXT NULL,
    criado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    atualizado_em TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_conf_elev_status
    ON public.confiabilidade_elevacoes (status, criado_em DESC);
CREATE INDEX IF NOT EXISTS idx_conf_elev_escopo
    ON public.confiabilidade_elevacoes (escopo_tipo, escopo_id, criado_em DESC);
CREATE TABLE IF NOT EXISTS public.comunicados_usuario (
    usuario_chave TEXT NOT NULL,
    comunicado TEXT NOT NULL,
    versao TEXT NOT NULL,
    fechado_em TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (usuario_chave, comunicado, versao)
);
"""


def agora_iso():
    return datetime.now(timezone.utc).isoformat()


def termo_hash():
    return hashlib.sha256(
        (TERMO_VERSAO + "|" + TERMO_TEXTO).encode("utf-8")).hexdigest()


def serializar(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {k: serializar(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [serializar(v) for v in obj]
    return obj


def num(v, padrao=0.0):
    try:
        if v is None or v == "":
            return padrao
        return float(v)
    except (TypeError, ValueError):
        return padrao


def mascarar_documento(doc):
    d = re.sub(r"\D", "", str(doc or ""))
    if len(d) == 11:
        return "***.***.***-" + d[-2:]
    if len(d) == 14:
        return "**.***.***/****-" + d[-2:]
    return "***" if d else None


def _norm(v):
    txt = unicodedata.normalize("NFKD", str(v or ""))
    return "".join(c for c in txt if not unicodedata.combining(c)).upper()


def _item(chave, rotulo, estado="NAO_CONECTADO", fonte=None, data=None,
          detalhe=None, valor=None):
    considerado = estado in ("COMPROVADO", "CONECTADO", "INFORMADO")
    return {
        "chave": chave,
        "rotulo": rotulo,
        "estado": estado,
        "estado_rotulo": {
            "COMPROVADO": "Comprovado",
            "CONECTADO": "Conectado",
            "INFORMADO": "Informado, sem comprovação anexada",
            "NAO_CONECTADO": "Não conectado / a confirmar",
        }[estado],
        "considerado": considerado,
        "comprovado": estado in ("COMPROVADO", "CONECTADO"),
        "fonte": fonte,
        "data": serializar(data) if data else None,
        "detalhe": detalhe,
        "valor": valor,
    }


def avaliar_itens(itens):
    """Nível CALCULADO a partir dos itens (função pura)."""
    por = {i["chave"]: i for i in itens}

    def comp(chave):
        return bool((por.get(chave) or {}).get("comprovado"))

    def consid(chave):
        return bool((por.get(chave) or {}).get("considerado"))

    patrimonio_comp = comp("imovel") or comp("veiculo")
    ouro = (
        comp("extrato_bancario") and comp("imposto_renda")
        and consid("investimentos")
        and (comp("relatorios_empresa") or consid("planejamento"))
        and patrimonio_comp
    )
    if ouro:
        nivel = "OURO"
    elif comp("extrato_bancario") or comp("investimentos"):
        nivel = "PRATA"
    else:
        nivel = "BRONZE"

    falta_ouro = []
    if not comp("extrato_bancario"):
        falta_ouro.append("Extrato bancário comprovado/conectado")
    if not comp("imposto_renda"):
        falta_ouro.append("Imposto de Renda comprovado")
    if not consid("investimentos"):
        falta_ouro.append("Investimentos/corretoras")
    if not (comp("relatorios_empresa") or consid("planejamento")):
        falta_ouro.append("Relatórios ou planejamento real")
    if not patrimonio_comp:
        falta_ouro.append("Comprovação de imóvel ou veículo")
    falta_prata = []
    if nivel == "BRONZE":
        falta_prata.append(
            "Extrato bancário comprovado/conectado ou investimentos "
            "comprovados")
    return {
        "nivel_calculado": nivel,
        "criterio": {
            "OURO": ("Extrato comprovado/conectado + Imposto de Renda "
                     "comprovado + investimentos + relatórios/"
                     "planejamento real + patrimônio comprovado "
                     "(imóvel ou veículo); recebíveis detalhados "
                     "quando existirem."),
            "PRATA": ("Extrato bancário comprovado/conectado ou "
                      "investimentos comprovados (fontes parciais)."),
            "BRONZE": ("Relatório simples, sem conexões validadas; "
                       "itens a confirmar."),
        }[nivel],
        "o_que_falta": falta_ouro if nivel != "OURO" else [],
        "o_que_falta_prata": falta_prata,
    }


def garantir_tabelas(cur):
    cur.execute(DDL)


def _tabela_existe(cur, nome):
    cur.execute("SELECT to_regclass(%s) AS reg", (f"public.{nome}",))
    row = cur.fetchone()
    return bool(row and row.get("reg"))


def _colunas(cur, tabela):
    cur.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema='public' AND table_name=%s", (tabela,))
    return {r["column_name"] for r in cur.fetchall()}


def _linhas(cur, tabela, where, params, ordem=""):
    if not _tabela_existe(cur, tabela):
        return []
    cur.execute(
        f"SELECT * FROM public.{tabela} WHERE {where} {ordem}", params)
    return [dict(r) for r in cur.fetchall()]


def _classificar_documento(tipo):
    t = _norm(tipo)
    if any(x in t for x in ("IRPF", "IRPJ", "IMPOSTO_RENDA", "IMPOSTO DE RENDA")):
        return "imposto_renda"
    if any(x in t for x in ("EXTRATO", "OPEN_FINANCE", "OPEN FINANCE")):
        return "extrato_bancario"
    if any(x in t for x in ("INVEST", "CORRETORA", "SALDO")):
        return "investimentos"
    if any(x in t for x in ("IMOVEL", "MATRICULA", "ESCRITURA")):
        return "imovel"
    if any(x in t for x in ("VEICULO", "CRLV", "CRV", "DETRAN")):
        return "veiculo"
    if any(x in t for x in ("RECEBIV", "CERC", "CIP", "AGENDA")):
        return "recebiveis"
    return None


def clientes_vinculados_empresa(cur, empresa_id):
    """Clientes da consultoria ligados ao login da empresa (sem misturar
    a carteira inteira do dono da consultoria)."""
    if not _tabela_existe(cur, "clientes_consultoria"):
        return []
    cols = _colunas(cur, "clientes_consultoria")
    achados = {}
    if "usuario_id" in cols and _tabela_existe(cur, "usuarios"):
        cur.execute(
            "/*conf:clientes-por-usuario*/ SELECT c.* "
            "FROM public.clientes_consultoria c "
            "JOIN public.usuarios u ON u.id::text = c.usuario_id::text "
            "WHERE u.empresa_id::text = %s", (str(empresa_id),))
        for r in cur.fetchall():
            achados[str(r["id"])] = dict(r)
    if "email" in cols and _tabela_existe(cur, "usuarios"):
        cur.execute(
            "/*conf:clientes-por-email*/ SELECT c.* "
            "FROM public.clientes_consultoria c "
            "JOIN public.usuarios u "
            "ON LOWER(TRIM(u.email)) = LOWER(TRIM(c.email)) "
            "WHERE u.empresa_id::text = %s "
            "AND COALESCE(c.email,'') <> ''", (str(empresa_id),))
        for r in cur.fetchall():
            achados[str(r["id"])] = dict(r)
    return list(achados.values())


def coletar_fontes(cur, empresa_id=None, cliente_id=None):
    """Coleta fontes reais do sujeito. Retorna itens + dados do relatório.

    cliente_id presente = sujeito é a pessoa/empresa do cadastro da
    consultoria; as fontes financeiras da empresa dona da consultoria
    NÃO entram. Sem cliente_id = sujeito é a empresa da conta.
    """
    clientes = []
    if cliente_id is not None:
        clientes = _linhas(cur, "clientes_consultoria", "id=%s",
                           (cliente_id,))
    elif empresa_id is not None:
        clientes = clientes_vinculados_empresa(cur, empresa_id)
    cliente_ids = [c["id"] for c in clientes]

    def sub(tabela):
        linhas = []
        for cid in cliente_ids:
            linhas += _linhas(cur, tabela, "cliente_id=%s", (cid,))
        return linhas

    patrimonio = sub("cliente_patrimonio")
    investimentos = sub("cliente_investimentos")
    bancos = sub("cliente_bancos")
    metas = sub("cliente_metas")
    seguros = sub("cliente_seguros")
    sucessao = sub("planos_sucessao")
    fiscal = sub("planejamentos_fiscais")
    documentos = []
    for cid in cliente_ids:
        documentos += _linhas(
            cur, "cliente_documentos", "cliente_id=%s", (cid,),
            "ORDER BY enviado_em DESC" if "enviado_em" in
            _colunas(cur, "cliente_documentos") else "")
    docs_por_item = {}
    for doc in documentos:
        chave = _classificar_documento(doc.get("tipo_documento"))
        if chave and chave not in docs_por_item:
            docs_por_item[chave] = doc

    contas_of = []
    lancamentos = {"receitas": 0.0, "despesas": 0.0, "meses": 0,
                   "historico": []}
    ecac = None
    if cliente_id is None and empresa_id is not None:
        contas_of = _linhas(cur, "open_finance_contas",
                            "empresa_id::text=%s", (str(empresa_id),))
        if _tabela_existe(cur, "lancamentos_contabeis"):
            cols = _colunas(cur, "lancamentos_contabeis")
            if {"tipo", "valor", "data_lancamento"} <= cols:
                cur.execute(
                    "/*conf:lancamentos-resumo*/ SELECT "
                    "COALESCE(SUM(CASE WHEN tipo IN ('RECEITA','CREDITO') "
                    "THEN valor ELSE 0 END),0) AS receitas, "
                    "COALESCE(SUM(CASE WHEN tipo IN ('DESPESA','DEBITO') "
                    "THEN valor ELSE 0 END),0) AS despesas, "
                    "COUNT(DISTINCT date_trunc('month', data_lancamento)) "
                    "AS meses FROM public.lancamentos_contabeis "
                    "WHERE empresa_id::text=%s", (str(empresa_id),))
                row = cur.fetchone() or {}
                lancamentos["receitas"] = num(row.get("receitas"))
                lancamentos["despesas"] = num(row.get("despesas"))
                lancamentos["meses"] = int(row.get("meses") or 0)
                cur.execute(
                    "/*conf:lancamentos-historico*/ SELECT "
                    "to_char(date_trunc('month', data_lancamento),"
                    "'YYYY-MM') AS mes, "
                    "COALESCE(SUM(CASE WHEN tipo IN ('RECEITA','CREDITO') "
                    "THEN valor ELSE 0 END),0) AS receitas, "
                    "COALESCE(SUM(CASE WHEN tipo IN ('DESPESA','DEBITO') "
                    "THEN valor ELSE 0 END),0) AS despesas "
                    "FROM public.lancamentos_contabeis "
                    "WHERE empresa_id::text=%s "
                    "GROUP BY 1 ORDER BY 1 DESC LIMIT 12",
                    (str(empresa_id),))
                lancamentos["historico"] = [
                    {"mes": r["mes"], "receitas": num(r.get("receitas")),
                     "despesas": num(r.get("despesas"))}
                    for r in reversed(cur.fetchall())]
        linhas_ecac = _linhas(cur, "ecac_situacao_fiscal",
                              "empresa_id::text=%s", (str(empresa_id),))
        ecac = linhas_ecac[-1] if linhas_ecac else None

    itens = {chave: _item(chave, rotulo) for chave, rotulo in ITENS_DEF}

    saldo_of = sum(num(c.get("saldo_disponivel")) for c in contas_of)
    saldo_bancos = sum(num(b.get("saldo")) for b in bancos)
    if contas_of:
        insts = sorted({(c.get("instituicao") or "").strip()
                        for c in contas_of} - {""})
        itens["extrato_bancario"] = _item(
            "extrato_bancario", "Extrato bancário / Open Finance",
            "CONECTADO", ", ".join(insts) or "Open Finance",
            detalhe=f"{len(contas_of)} conta(s) conectada(s)",
            valor=round(saldo_of, 2))
    elif "extrato_bancario" in docs_por_item:
        doc = docs_por_item["extrato_bancario"]
        itens["extrato_bancario"] = _item(
            "extrato_bancario", "Extrato bancário / Open Finance",
            "COMPROVADO", doc.get("nome_arquivo"),
            doc.get("enviado_em"), "Extrato anexado")
    elif bancos:
        itens["extrato_bancario"] = _item(
            "extrato_bancario", "Extrato bancário / Open Finance",
            "INFORMADO",
            ", ".join(sorted({b.get("banco") or "" for b in bancos} - {""})),
            detalhe="Conta/saldo informados no cadastro, sem extrato "
                    "anexado nem conexão",
            valor=round(saldo_bancos, 2))

    total_invest = sum(num(i.get("valor")) for i in investimentos)
    if "investimentos" in docs_por_item:
        doc = docs_por_item["investimentos"]
        itens["investimentos"] = _item(
            "investimentos", "Investimentos / corretoras", "COMPROVADO",
            doc.get("nome_arquivo"), doc.get("enviado_em"),
            "Saldo de investimentos anexado",
            round(total_invest, 2) if investimentos else None)
    elif investimentos:
        insts = sorted({(i.get("instituicao") or "").strip()
                        for i in investimentos} - {""})
        itens["investimentos"] = _item(
            "investimentos", "Investimentos / corretoras",
            "CONECTADO" if insts else "INFORMADO",
            ", ".join(insts) or "Cadastro de investimentos",
            detalhe=f"{len(investimentos)} posição(ões) cadastrada(s)",
            valor=round(total_invest, 2))

    if "imposto_renda" in docs_por_item:
        doc = docs_por_item["imposto_renda"]
        itens["imposto_renda"] = _item(
            "imposto_renda", "Imposto de Renda", "COMPROVADO",
            doc.get("nome_arquivo"), doc.get("enviado_em"),
            "Entrega/declaração anexada")

    for chave, tipo in (("imovel", "IMOVEL"), ("veiculo", "VEICULO")):
        bens = [p for p in patrimonio
                if _norm(p.get("tipo")) == tipo]
        rotulo = dict(ITENS_DEF)[chave]
        if chave in docs_por_item:
            doc = docs_por_item[chave]
            itens[chave] = _item(
                chave, rotulo, "COMPROVADO", doc.get("nome_arquivo"),
                doc.get("enviado_em"), "Documento de comprovação anexado",
                round(sum(num(b.get("valor")) for b in bens), 2)
                if bens else None)
        elif bens:
            itens[chave] = _item(
                chave, rotulo, "INFORMADO",
                "; ".join(b.get("descricao") or tipo for b in bens),
                detalhe="Bem informado no cadastro, sem documento "
                        "de comprovação anexado",
                valor=round(sum(num(b.get("valor")) for b in bens), 2))

    if "recebiveis" in docs_por_item:
        doc = docs_por_item["recebiveis"]
        itens["recebiveis"] = _item(
            "recebiveis", "Recebíveis enviados / agenda", "COMPROVADO",
            doc.get("nome_arquivo"), doc.get("enviado_em"),
            "Agenda/recebíveis anexados")

    if lancamentos["receitas"] > 0 or lancamentos["despesas"] > 0:
        itens["relatorios_empresa"] = _item(
            "relatorios_empresa", "Relatórios / lançamentos da empresa",
            "CONECTADO", "Lançamentos contábeis do EDRAS",
            detalhe=f"{lancamentos['meses']} mês(es) com lançamentos",
            valor=round(lancamentos["receitas"], 2))

    partes_planej = []
    if metas:
        partes_planej.append(f"{len(metas)} meta(s)")
    if sucessao:
        partes_planej.append("sucessão patrimonial")
    if fiscal:
        partes_planej.append("planejamento fiscal")
    if investimentos and any(num(i.get("aporte_mensal")) > 0
                             for i in investimentos):
        partes_planej.append("aportes de investimento")
    if partes_planej:
        itens["planejamento"] = _item(
            "planejamento",
            "Planejamento financeiro, fiscal, sucessão e metas",
            "INFORMADO", ", ".join(partes_planej),
            detalhe="Planejamento existente no cadastro")

    lista_itens = [itens[chave] for chave, _ in ITENS_DEF]
    avaliacao = avaliar_itens(lista_itens)
    return {
        "clientes": clientes,
        "itens": lista_itens,
        "avaliacao": avaliacao,
        "documentos": documentos,
        "patrimonio": patrimonio,
        "investimentos": investimentos,
        "bancos": bancos,
        "metas": metas,
        "seguros": seguros,
        "sucessao": sucessao,
        "fiscal": fiscal,
        "contas_of": contas_of,
        "saldo_of": round(saldo_of, 2),
        "saldo_bancos": round(saldo_bancos, 2),
        "total_investimentos": round(total_invest, 2),
        "lancamentos": lancamentos,
        "ecac": ecac,
    }


def ler_estado(cur, escopo_tipo, escopo_id):
    garantir_tabelas(cur)
    cur.execute(
        "/*conf:estado*/ SELECT * FROM public.confiabilidade_niveis "
        "WHERE escopo_tipo=%s AND escopo_id=%s",
        (escopo_tipo, str(escopo_id)))
    nivel = cur.fetchone()
    cur.execute(
        "/*conf:pendente*/ SELECT * FROM public.confiabilidade_elevacoes "
        "WHERE escopo_tipo=%s AND escopo_id=%s "
        "AND status='AGUARDANDO_VALIDACAO' "
        "ORDER BY criado_em DESC LIMIT 1",
        (escopo_tipo, str(escopo_id)))
    pendente = cur.fetchone()
    cur.execute(
        "/*conf:ultima-decisao*/ SELECT * FROM "
        "public.confiabilidade_elevacoes "
        "WHERE escopo_tipo=%s AND escopo_id=%s "
        "AND status IN ('APROVADA','RECUSADA','TERMO_RECUSADO') "
        "ORDER BY criado_em DESC LIMIT 1",
        (escopo_tipo, str(escopo_id)))
    ultima = cur.fetchone()
    efetivo = (nivel or {}).get("nivel_efetivo") or "BRONZE"
    if efetivo not in NIVEIS:
        efetivo = "BRONZE"
    return {
        "nivel_efetivo": efetivo,
        "validado_por": (nivel or {}).get("validado_por"),
        "validado_em": serializar((nivel or {}).get("validado_em")),
        "protocolo_termo": (nivel or {}).get("protocolo_termo"),
        "pendente": _elevacao_publica(pendente) if pendente else None,
        "ultima_decisao": _elevacao_publica(ultima) if ultima else None,
    }


def _elevacao_publica(row):
    if not row:
        return None
    try:
        itens = json.loads(row.get("itens_json") or "[]")
    except (TypeError, ValueError):
        itens = []
    try:
        aviso = json.loads(row.get("aviso_json") or "null")
    except (TypeError, ValueError):
        aviso = None
    return {
        "id": row.get("id"),
        "escopo_tipo": row.get("escopo_tipo"),
        "escopo_id": row.get("escopo_id"),
        "empresa_id": row.get("empresa_id"),
        "cliente_id": row.get("cliente_id"),
        "nome": row.get("nome"),
        "tipo_pessoa": row.get("tipo_pessoa"),
        "documento_mascarado": row.get("documento_mascarado"),
        "nivel_atual": row.get("nivel_atual"),
        "nivel_pretendido": row.get("nivel_pretendido"),
        "status": row.get("status"),
        "itens": itens,
        "termo_versao": row.get("termo_versao"),
        "termo_hash": row.get("termo_hash"),
        "protocolo": row.get("protocolo"),
        "aceito_por": row.get("aceito_por"),
        "aceito_em": serializar(row.get("aceito_em")),
        "decidido_por": row.get("decidido_por"),
        "decidido_em": serializar(row.get("decidido_em")),
        "motivo_recusa": row.get("motivo_recusa"),
        "aviso": aviso,
        "criado_em": serializar(row.get("criado_em")),
    }


def status_confiabilidade(cur, escopo_tipo, escopo_id, empresa_id=None,
                          cliente_id=None):
    fontes = coletar_fontes(cur, empresa_id=empresa_id,
                            cliente_id=cliente_id)
    estado = ler_estado(cur, escopo_tipo, escopo_id)
    calculado = fontes["avaliacao"]["nivel_calculado"]
    efetivo = estado["nivel_efetivo"]
    pendente = estado["pendente"]
    if pendente:
        situacao = "AGUARDANDO_VALIDACAO"
    elif ORDEM[calculado] > ORDEM[efetivo]:
        situacao = "TERMO_PENDENTE"
    elif ORDEM[calculado] < ORDEM[efetivo]:
        situacao = "FONTES_ABAIXO_DO_NIVEL_EFETIVO"
    else:
        situacao = "EM_DIA"
    return {
        "escopo_tipo": escopo_tipo,
        "escopo_id": str(escopo_id),
        "nivel": efetivo,
        "rotulo": ROTULOS[efetivo],
        "cor": CORES[efetivo],
        "medalha": MEDALHAS[efetivo],
        "nivel_efetivo": efetivo,
        "nivel_calculado": calculado,
        "rotulo_calculado": ROTULOS[calculado],
        "situacao": situacao,
        "aguardando_validacao": bool(pendente),
        "termo_pendente": situacao == "TERMO_PENDENTE",
        "itens": fontes["itens"],
        "criterio": fontes["avaliacao"]["criterio"],
        "o_que_falta": fontes["avaliacao"]["o_que_falta"],
        "validado_por": estado["validado_por"],
        "validado_em": estado["validado_em"],
        "protocolo_termo": estado["protocolo_termo"],
        "pendente": pendente,
        "ultima_decisao": estado["ultima_decisao"],
        "termo": {"versao": TERMO_VERSAO, "texto": TERMO_TEXTO,
                  "hash": termo_hash()},
        "_fontes": fontes,
    }


def status_publico(status):
    return {k: v for k, v in status.items() if not k.startswith("_")}


def nivel_efetivo_leve(cur, empresa_id):
    """Só o nível efetivo gravado + pendência (listas/radar, sem coletar
    fontes de todas as empresas). Sem registro validado = Bronze."""
    try:
        estado = ler_estado(cur, "EMPRESA", str(empresa_id))
    except Exception:
        estado = {"nivel_efetivo": "BRONZE", "pendente": None,
                  "validado_por": None, "validado_em": None,
                  "protocolo_termo": None}
    efetivo = estado["nivel_efetivo"]
    return {
        "nivel": efetivo,
        "rotulo": ROTULOS[efetivo],
        "cor": CORES[efetivo],
        "medalha": MEDALHAS[efetivo],
        "nivel_efetivo": efetivo,
        "aguardando_validacao": bool(estado.get("pendente")),
        "validado_por": estado.get("validado_por"),
        "validado_em": estado.get("validado_em"),
        "protocolo_termo": estado.get("protocolo_termo"),
    }


def criar_elevacao(cur, escopo_tipo, escopo_id, empresa_id, cliente_id,
                   nome, tipo_pessoa, documento, status, aceito_por,
                   aceite):
    """Grava elevação aguardando validação, ou o registro de termo
    recusado. Não muda o nível efetivo em nenhum dos dois casos."""
    garantir_tabelas(cur)
    agora = agora_iso()
    calculado = status["nivel_calculado"]
    efetivo = status["nivel_efetivo"]
    base = "|".join([escopo_tipo, str(escopo_id), efetivo, calculado,
                     aceito_por or "", agora, termo_hash()])
    protocolo = "CONF-EDRAS-{}-{}".format(
        agora[:4],
        hashlib.sha256(base.encode("utf-8")).hexdigest()[:10].upper())
    novo_status = "AGUARDANDO_VALIDACAO" if aceite else "TERMO_RECUSADO"
    cur.execute(
        "/*conf:criar-elevacao*/ INSERT INTO "
        "public.confiabilidade_elevacoes "
        "(escopo_tipo, escopo_id, empresa_id, cliente_id, nome, "
        "tipo_pessoa, documento_mascarado, nivel_atual, "
        "nivel_pretendido, status, itens_json, termo_versao, "
        "termo_hash, protocolo, aceito_por, aceito_em) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
        "RETURNING *",
        (escopo_tipo, str(escopo_id),
         str(empresa_id) if empresa_id is not None else None,
         cliente_id, nome, tipo_pessoa, mascarar_documento(documento),
         efetivo, calculado, novo_status,
         json.dumps(status["itens"], ensure_ascii=False, default=str),
         TERMO_VERSAO, termo_hash(), protocolo, aceito_por,
         agora if aceite else None))
    return _elevacao_publica(cur.fetchone())


def fila_validacao(cur, limite=100):
    garantir_tabelas(cur)
    cur.execute(
        "/*conf:fila*/ SELECT * FROM public.confiabilidade_elevacoes "
        "WHERE status='AGUARDANDO_VALIDACAO' "
        "ORDER BY criado_em ASC LIMIT %s", (limite,))
    return [_elevacao_publica(r) for r in cur.fetchall()]


def decidir_elevacao(cur, elevacao_id, aprovar, decidido_por, motivo=None):
    """Aprovar efetiva o nível; recusar mantém o anterior. Devolve
    (elevacao, erro) — erro é texto quando nada foi decidido."""
    garantir_tabelas(cur)
    cur.execute(
        "/*conf:elevacao-por-id*/ SELECT * FROM "
        "public.confiabilidade_elevacoes WHERE id=%s FOR UPDATE",
        (elevacao_id,))
    row = cur.fetchone()
    if not row:
        return None, "Elevação não encontrada."
    if row.get("status") != "AGUARDANDO_VALIDACAO":
        return None, "Esta elevação já foi decidida."
    agora = agora_iso()
    novo_status = "APROVADA" if aprovar else "RECUSADA"
    cur.execute(
        "/*conf:decidir-elevacao*/ UPDATE "
        "public.confiabilidade_elevacoes SET status=%s, "
        "decidido_por=%s, decidido_em=%s, motivo_recusa=%s, "
        "atualizado_em=now() WHERE id=%s RETURNING *",
        (novo_status, decidido_por, agora,
         None if aprovar else motivo, elevacao_id))
    decidida = cur.fetchone()
    if aprovar:
        cur.execute(
            "/*conf:gravar-nivel*/ INSERT INTO "
            "public.confiabilidade_niveis "
            "(escopo_tipo, escopo_id, empresa_id, cliente_id, "
            "nivel_efetivo, validado_por, validado_em, protocolo_termo) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (escopo_tipo, escopo_id) DO UPDATE SET "
            "empresa_id=EXCLUDED.empresa_id, "
            "cliente_id=EXCLUDED.cliente_id, "
            "nivel_efetivo=EXCLUDED.nivel_efetivo, "
            "validado_por=EXCLUDED.validado_por, "
            "validado_em=EXCLUDED.validado_em, "
            "protocolo_termo=EXCLUDED.protocolo_termo, "
            "atualizado_em=now()",
            (row["escopo_tipo"], row["escopo_id"], row.get("empresa_id"),
             row.get("cliente_id"), row["nivel_pretendido"],
             decidido_por, agora, row.get("protocolo")))
    return _elevacao_publica(decidida), None


def registrar_aviso(cur, elevacao_id, aviso):
    garantir_tabelas(cur)
    cur.execute(
        "/*conf:aviso*/ UPDATE public.confiabilidade_elevacoes "
        "SET aviso_json=%s, atualizado_em=now() WHERE id=%s",
        (json.dumps(aviso, ensure_ascii=False, default=str), elevacao_id))


def montar_relatorio(status, sujeito, incluir_anexos=False, apie=None):
    """Seções reais do relatório a partir das fontes coletadas.

    Sem fonte real, a seção diz "sem dados suficientes" — rating,
    lucro, capacidade e gráfico nunca são inventados.
    """
    f = status["_fontes"]
    clientes = f["clientes"]
    cliente = clientes[0] if clientes else {}
    lanc = f["lancamentos"]
    meses = max(lanc["meses"], 1)
    receita_mes = lanc["receitas"] / meses if lanc["receitas"] > 0 else 0
    despesa_mes = lanc["despesas"] / meses if lanc["despesas"] > 0 else 0
    renda = sum(num(c.get("renda_mensal")) +
                num(c.get("outras_receitas_mensais")) for c in clientes)
    fiscal = f["fiscal"][0] if f["fiscal"] else {}
    lucro = None
    lucro_fonte = None
    if lanc["receitas"] > 0:
        lucro = round(receita_mes - despesa_mes, 2)
        lucro_fonte = "Lançamentos contábeis (receitas − despesas, média mensal)"
    elif num(fiscal.get("receita_bruta_anual")) > 0 and \
            num(fiscal.get("margem_lucro_pct")) > 0:
        lucro = round(num(fiscal["receita_bruta_anual"]) *
                      num(fiscal["margem_lucro_pct"]) / 100 / 12, 2)
        lucro_fonte = "Planejamento fiscal (receita anual × margem informada ÷ 12)"

    saldo = f["saldo_of"] + f["saldo_bancos"]
    debitos = num((f["ecac"] or {}).get("total_debitos_abertos"))
    rating = None
    capacidade = None
    apie_vigente = bool(apie and apie.get("vigente"))
    if apie_vigente and (receita_mes > 0 or renda > 0):
        base = receita_mes or renda
        margem = (lucro / receita_mes) if (lucro is not None and
                                           receita_mes > 0) else None
        pontos = 55.0
        if margem is not None:
            pontos += max(-15.0, min(25.0, margem * 60))
        if saldo > 0 and base > 0:
            pontos += min(12.0, saldo / base * 4)
        if debitos > 0:
            pontos -= min(20.0, 5 + debitos / max(base, 1) * 5)
        if f["total_investimentos"] > 0:
            pontos += 5
        score = round(max(0.0, min(100.0, pontos)), 1)
        letra = ("AA" if score >= 85 else "A" if score >= 75 else
                 "B" if score >= 60 else "C" if score >= 45 else "D")
        rating = {
            "score": score, "letra": letra,
            "base": ("Estimativa EDRAS a partir de receita/renda real, "
                     "margem, saldo, investimentos e débitos fiscais "
                     "registrados. Não é rating de agência nem do BACEN."),
        }
        if lucro is not None and lucro > 0:
            capacidade = {
                "parcela_mensal_segura": round(lucro * 0.30, 2),
                "base": "30% do lucro mensal estimado (conservador).",
            }
        elif renda > 0:
            capacidade = {
                "parcela_mensal_segura": round(renda * 0.30, 2),
                "base": "30% da renda mensal informada (conservador).",
            }

    # Itens levados em consideração para a análise de rating: sempre
    # listados, considerados ou não. Sem fonte real, o item diz que
    # não tem/sem dados — rating nenhum é inventado.
    margem_rating = (lucro / receita_mes) if (
        lucro is not None and receita_mes > 0) else None
    from services import apie_perfil as _apie
    rating_itens = [_apie.item_considerado(apie), {
            "item": "Receita mensal média / renda mensal informada",
            "considerado": bool(receita_mes > 0 or renda > 0),
            "fonte": ("Lançamentos contábeis" if receita_mes > 0 else
                      "Cadastro do cliente" if renda > 0 else None),
            "valor": round(receita_mes or renda, 2) or None,
            "efeito": ("Base da análise de rating e da capacidade de "
                       "pagamento." if (receita_mes > 0 or renda > 0)
                       else "Não tem: sem receita/renda real registrada."),
        },
        {
            "item": "Margem / lucro mensal estimado",
            "considerado": margem_rating is not None,
            "fonte": lucro_fonte if margem_rating is not None else None,
            "valor": (round(margem_rating * 100, 2)
                      if margem_rating is not None else None),
            "unidade": "%",
            "efeito": ("Margem maior melhora o rating; margem negativa "
                       "piora." if margem_rating is not None else
                       "Não tem: sem lucro/margem calculável de fonte real."),
        },
        {
            "item": "Saldo em contas / extrato bancário",
            "considerado": saldo > 0,
            "fonte": ("Open Finance/contas cadastradas" if saldo > 0
                      else None),
            "valor": round(saldo, 2) or None,
            "efeito": ("Liquidez registrada melhora o rating."
                       if saldo > 0 else
                       "Não tem: sem saldo/extrato real registrado."),
        },
        {
            "item": "Investimentos / corretoras",
            "considerado": f["total_investimentos"] > 0,
            "fonte": ("Cadastro/documento de investimentos"
                      if f["total_investimentos"] > 0 else None),
            "valor": f["total_investimentos"] or None,
            "efeito": ("Reserva/investimento registrado melhora o rating."
                       if f["total_investimentos"] > 0 else
                       "Não tem: sem investimento real registrado."),
        },
        {
            "item": "Débitos fiscais abertos / CND",
            "considerado": bool(f["ecac"]),
            "fonte": "e-CAC" if f["ecac"] else None,
            "valor": debitos if f["ecac"] else None,
            "efeito": (
                "Débito fiscal aberto piora o rating." if debitos > 0
                else "Posição fiscal registrada sem débito aberto."
                if f["ecac"] else
                "Não tem: sem posição fiscal/e-CAC registrada."),
        },
    ]
    if rating is None:
        for item in rating_itens:
            if not item["considerado"]:
                item["efeito"] += " Sem dados suficientes para rating."

    sucessao = f["sucessao"][0] if f["sucessao"] else None
    graficos = []
    if lanc["historico"]:
        graficos.append({
            "titulo": "Receitas × despesas por mês (lançamentos)",
            "series": lanc["historico"],
        })
    contas = [{"rotulo": c.get("instituicao") or "Open Finance",
               "valor": num(c.get("saldo_disponivel"))}
              for c in f["contas_of"]]
    contas += [{"rotulo": b.get("banco") or "Banco informado",
                "valor": num(b.get("saldo"))} for b in f["bancos"]]
    if contas:
        graficos.append({"titulo": "Saldo por conta/banco",
                         "barras": contas})
    if f["investimentos"]:
        graficos.append({
            "titulo": "Investimentos por posição",
            "barras": [{
                "rotulo": (i.get("instituicao") or i.get("tipo") or
                           "Investimento"),
                "valor": num(i.get("valor")),
            } for i in f["investimentos"]],
        })

    anexos = []
    for doc in f["documentos"]:
        anexo = {
            "id": doc.get("id"),
            "tipo_documento": doc.get("tipo_documento"),
            "nome_arquivo": doc.get("nome_arquivo"),
            "mime_type": doc.get("mime_type"),
            "tamanho_bytes": doc.get("tamanho_bytes"),
            "enviado_em": serializar(doc.get("enviado_em")),
            "item": _classificar_documento(doc.get("tipo_documento")),
            "incluido_no_relatorio": False,
        }
        if incluir_anexos and doc.get("conteudo_base64"):
            anexo["conteudo_base64"] = doc["conteudo_base64"]
            anexo["incluido_no_relatorio"] = True
        anexos.append(anexo)

    sem_dados = not (receita_mes > 0 or renda > 0 or saldo > 0 or
                     f["total_investimentos"] > 0 or f["patrimonio"] or
                     f["metas"] or sucessao or fiscal)
    return {
        "sujeito": sujeito,
        "confiabilidade": status_publico(status),
        "sem_dados_suficientes": sem_dados,
        "apie": apie,
        "diagnostico_completo": apie_vigente,
        "rating_estimado": rating,
        "rating_itens_considerados": rating_itens,
        "capacidade_pagamento": capacidade,
        "estimativa_lucro_mensal": (
            {"valor": lucro, "fonte": lucro_fonte}
            if lucro is not None else None),
        "financeiro": {
            "receita_mensal_media": round(receita_mes, 2) or None,
            "despesa_mensal_media": round(despesa_mes, 2) or None,
            "renda_mensal_informada": round(renda, 2) or None,
            "saldo_contas": round(saldo, 2) or None,
            "investimentos_total": f["total_investimentos"] or None,
            "patrimonio_total": round(sum(
                num(p.get("valor")) for p in f["patrimonio"]), 2) or None,
            "debitos_fiscais_abertos": debitos or None,
            "status_cnd": (f["ecac"] or {}).get("status_cnd"),
        },
        "graficos": graficos,
        "planejamento_financeiro": {
            "metas": serializar(f["metas"]),
            "aportes_mensais_investimentos": round(sum(
                num(i.get("aporte_mensal")) for i in f["investimentos"]),
                2) or None,
            "seguros": serializar(f["seguros"]),
        },
        "planejamento_fiscal": serializar(fiscal) if fiscal else None,
        "sucessao_patrimonial": serializar(sucessao) if sucessao else None,
        "meta_profissional": {
            "profissao": cliente.get("profissao"),
            "empresa_trabalho": cliente.get("empresa_trabalho"),
            "metas": serializar(f["metas"]),
            "observacao": (
                None if (cliente.get("profissao") or f["metas"]) else
                "Meta profissional não informada no cadastro."),
        },
        "anexos": anexos,
        "anexos_incluidos": bool(incluir_anexos and any(
            a["incluido_no_relatorio"] for a in anexos)),
    }


def _doc_exemplo(tipo, nome):
    """Cópia fictícia de documento (SVG marcado EXEMPLO)."""
    import base64 as _b64
    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' width='720' height='420'>"
        "<rect width='720' height='420' fill='#fffbeb'/>"
        "<rect x='18' y='18' width='684' height='384' fill='none' "
        "stroke='#c7a66a' stroke-width='4'/>"
        "<text x='360' y='120' text-anchor='middle' font-family='serif' "
        "font-size='34' fill='#8a6d1f'>EXEMPLO FICTÍCIO</text>"
        f"<text x='360' y='190' text-anchor='middle' font-family='serif' "
        f"font-size='28' fill='#333'>{nome}</text>"
        "<text x='360' y='250' text-anchor='middle' font-size='20' "
        "fill='#666'>Documento de demonstração — sem valor real</text>"
        "<text x='360' y='330' text-anchor='middle' font-size='18' "
        "fill='#8a6d1f'>EDRAS 360 — AUTENTICIDADE (exemplo)</text></svg>")
    return {
        "id": None, "tipo_documento": tipo, "nome_arquivo": nome,
        "mime_type": "image/svg+xml",
        "tamanho_bytes": len(svg.encode("utf-8")),
        "conteudo_base64": _b64.b64encode(
            svg.encode("utf-8")).decode("ascii"),
        "enviado_em": "2026-01-01T00:00:00+00:00",
    }


def _fontes_exemplo(nivel):
    """Fontes fictícias no mesmo formato das reais (sem tocar no banco)."""
    base = {
        "clientes": [], "documentos": [], "patrimonio": [],
        "investimentos": [], "bancos": [], "metas": [], "seguros": [],
        "sucessao": [], "fiscal": [], "contas_of": [],
        "saldo_of": 0.0, "saldo_bancos": 0.0,
        "total_investimentos": 0.0,
        "lancamentos": {"receitas": 0.0, "despesas": 0.0, "meses": 0,
                        "historico": []},
        "ecac": None,
    }
    itens = {c: _item(c, r) for c, r in ITENS_DEF}
    if nivel == "BRONZE":
        base["clientes"] = [{
            "nome": "Cliente Exemplo Bronze (fictício)",
            "profissao": None, "renda_mensal": 0,
            "outras_receitas_mensais": 0,
        }]
        lista = [itens[c] for c, _ in ITENS_DEF]
        base.update({"itens": lista, "avaliacao": avaliar_itens(lista)})
        return base

    ouro = nivel == "OURO"
    base["clientes"] = [{
        "nome": (f"Empresa Exemplo {ROTULOS[nivel]} Ltda (fictícia)"
                 if ouro else "Cliente Exemplo Prata (fictício)"),
        "profissao": "Empresário (exemplo)" if ouro else "Analista (exemplo)",
        "empresa_trabalho": "Empresa Exemplo (fictícia)",
        "renda_mensal": 0 if ouro else 12000,
        "outras_receitas_mensais": 0,
    }]
    base["contas_of"] = [{
        "instituicao": "Banco Exemplo", "saldo_disponivel": 95000 if ouro else 28000,
    }]
    base["saldo_of"] = 95000.0 if ouro else 28000.0
    base["investimentos"] = [{
        "tipo": "CDB", "instituicao": "Corretora Exemplo",
        "valor": 180000 if ouro else 45000,
        "aporte_mensal": 6000 if ouro else 1500,
    }]
    base["total_investimentos"] = 180000.0 if ouro else 45000.0
    base["metas"] = [{
        "descricao": "Meta exemplo de expansão/reserva",
        "valor_alvo": 600000 if ouro else 90000,
        "valor_atual": 180000 if ouro else 45000,
        "prazo": "2028-12-31", "status": "EM_ANDAMENTO",
    }]
    base["sucessao"] = [{
        "necessidade_total": 1200000 if ouro else 500000,
        "cobertura_total": 900000 if ouro else 220000,
        "gap": 300000 if ouro else 280000,
        "status_atendimento": "PARCIAL",
        "analise_texto": "Análise de sucessão de exemplo, com dados fictícios.",
    }]
    base["fiscal"] = [{
        "regime_atual": "LUCRO_PRESUMIDO" if ouro else "SIMPLES_NACIONAL",
        "receita_bruta_anual": 1440000 if ouro else 0,
        "margem_lucro_pct": 22 if ouro else 0,
        "recomendacao": "Recomendação fiscal de exemplo (fictícia).",
        "economia_anual_estimada": 36000 if ouro else 0,
    }]
    itens["extrato_bancario"] = _item(
        "extrato_bancario", dict(ITENS_DEF)["extrato_bancario"],
        "CONECTADO", "Banco Exemplo (fictício)",
        detalhe="Conta de exemplo conectada", valor=base["saldo_of"])
    itens["investimentos"] = _item(
        "investimentos", dict(ITENS_DEF)["investimentos"],
        "COMPROVADO" if ouro else "CONECTADO",
        "Corretora Exemplo (fictícia)",
        detalhe="Saldo de investimentos de exemplo",
        valor=base["total_investimentos"])
    itens["planejamento"] = _item(
        "planejamento", dict(ITENS_DEF)["planejamento"], "INFORMADO",
        "Metas, sucessão e planejamento fiscal de exemplo",
        detalhe="Planejamento fictício de demonstração")
    if ouro:
        base["patrimonio"] = [
            {"tipo": "IMOVEL", "descricao": "Imóvel exemplo",
             "valor": 900000},
            {"tipo": "VEICULO", "descricao": "Veículo exemplo",
             "valor": 220000},
        ]
        base["documentos"] = [
            _doc_exemplo("IRPJ", "entrega-imposto-renda-exemplo.svg"),
            _doc_exemplo("EXTRATO", "extrato-bancario-exemplo.svg"),
            _doc_exemplo("SALDO_INVESTIMENTOS",
                         "saldo-investimentos-exemplo.svg"),
            _doc_exemplo("MATRICULA_IMOVEL", "matricula-imovel-exemplo.svg"),
            _doc_exemplo("DOCUMENTO_VEICULO",
                         "documento-veiculo-exemplo.svg"),
            _doc_exemplo("RECEBIVEIS", "recebiveis-exemplo.svg"),
        ]
        base["lancamentos"] = {
            "receitas": 360000.0, "despesas": 252000.0, "meses": 3,
            "historico": [
                {"mes": "2026-10", "receitas": 110000, "despesas": 80000},
                {"mes": "2026-11", "receitas": 120000, "despesas": 84000},
                {"mes": "2026-12", "receitas": 130000, "despesas": 88000},
            ],
        }
        base["ecac"] = {"status_cnd": "REGULAR",
                        "total_debitos_abertos": 0}
        itens["imposto_renda"] = _item(
            "imposto_renda", dict(ITENS_DEF)["imposto_renda"],
            "COMPROVADO", "entrega-imposto-renda-exemplo.svg",
            detalhe="Entrega de exemplo anexada")
        itens["imovel"] = _item(
            "imovel", dict(ITENS_DEF)["imovel"], "COMPROVADO",
            "matricula-imovel-exemplo.svg",
            detalhe="Matrícula de exemplo anexada", valor=900000)
        itens["veiculo"] = _item(
            "veiculo", dict(ITENS_DEF)["veiculo"], "COMPROVADO",
            "documento-veiculo-exemplo.svg",
            detalhe="Documento de exemplo anexado", valor=220000)
        itens["recebiveis"] = _item(
            "recebiveis", dict(ITENS_DEF)["recebiveis"], "COMPROVADO",
            "recebiveis-exemplo.svg",
            detalhe="Agenda de recebíveis de exemplo anexada")
        itens["relatorios_empresa"] = _item(
            "relatorios_empresa", dict(ITENS_DEF)["relatorios_empresa"],
            "CONECTADO", "Lançamentos de exemplo",
            detalhe="3 meses fictícios", valor=360000)
    else:
        base["documentos"] = [
            {"id": None, "tipo_documento": "EXTRATO",
             "nome_arquivo": "extrato-exemplo.pdf",
             "mime_type": "application/pdf", "tamanho_bytes": 0,
             "conteudo_base64": None,
             "enviado_em": "2026-01-01T00:00:00+00:00"},
        ]
        base["patrimonio"] = [{
            "tipo": "IMOVEL", "descricao": "Apartamento informado (exemplo)",
            "valor": 450000,
        }]
        itens["imovel"] = _item(
            "imovel", dict(ITENS_DEF)["imovel"], "INFORMADO",
            "Apartamento informado (exemplo)",
            detalhe="Informado sem comprovação anexada", valor=450000)
    lista = [itens[c] for c, _ in ITENS_DEF]
    base.update({"itens": lista, "avaliacao": avaliar_itens(lista)})
    return base


def relatorios_exemplos():
    """Três relatórios completos fictícios (Ouro/Prata/Bronze).

    Não lê nem grava banco, não mistura com cliente real e não emite
    diagnóstico/nível de ninguém: é demonstração marcada como exemplo.
    """
    exemplos = []
    for nivel in ("OURO", "PRATA", "BRONZE"):
        fontes = _fontes_exemplo(nivel)
        avaliacao = fontes["avaliacao"]
        status = {
            "escopo_tipo": "EXEMPLO", "escopo_id": nivel.lower(),
            "nivel": nivel, "rotulo": ROTULOS[nivel], "cor": CORES[nivel],
            "medalha": MEDALHAS[nivel], "nivel_efetivo": nivel,
            "nivel_calculado": avaliacao["nivel_calculado"],
            "rotulo_calculado": ROTULOS[avaliacao["nivel_calculado"]],
            "situacao": "EXEMPLO_FICTICIO",
            "aguardando_validacao": False, "termo_pendente": False,
            "itens": fontes["itens"], "criterio": avaliacao["criterio"],
            "o_que_falta": avaliacao["o_que_falta"],
            "validado_por": "Exemplo fictício — sem validação real",
            "validado_em": None,
            "protocolo_termo": f"EXEMPLO-{nivel}-FICTICIO",
            "pendente": None, "ultima_decisao": None,
            "termo": {"versao": TERMO_VERSAO, "texto": TERMO_TEXTO,
                      "hash": termo_hash()},
            "_fontes": fontes,
        }
        sujeito = {
            "nome": fontes["clientes"][0]["nome"],
            "tipo_pessoa": "PJ" if nivel == "OURO" else "PF",
            "documento_mascarado": "**.***.***/****-00 (fictício)"
            if nivel == "OURO" else "***.***.***-00 (fictício)",
            "escopo_tipo": "EXEMPLO", "escopo_id": nivel.lower(),
            "pode_aceitar_termo": False,
        }
        relatorio = montar_relatorio(
            status, sujeito, incluir_anexos=(nivel == "OURO"),
            apie={"nome": "APIE — Análise do Perfil do Investidor "
                          "Empresário (exemplo fictício)",
                  "respondido": True, "vigente": True,
                  "status": "vigente", "perfil": "MODERADO",
                  "rotulo": "Moderado", "pontuacao": 55.0,
                  "leitura_empresario": "Perfil moderado de exemplo.",
                  "respondido_em": None, "valido_ate": None})
        relatorio.update({
            "exemplo": True,
            "ficticio": True,
            "nivel_exemplo": nivel,
            "aviso_exemplo": (
                "RELATÓRIO DE EXEMPLO — dados fictícios de demonstração. "
                "Não é cliente real, não foi emitido para ninguém e não "
                "grava diagnóstico nem nível de confiabilidade."),
            "anexos_solicitados": True,
        })
        if nivel != "OURO":
            relatorio["anexos_motivo"] = (
                "Cópias dos documentos só entram no relatório Ouro "
                "validado; neste exemplo "
                f"{ROTULOS[nivel]} os anexos são só listados.")
        exemplos.append(relatorio)
    return exemplos


COMUNICADO_VERSAO = "2026-12-24.1"
COMUNICADO_PRIMEIRO_ACESSO = {
    "versao": COMUNICADO_VERSAO,
    "titulo": "Bem-vindo ao EDRAS 360°",
    "o_que_e": (
        "O EDRAS 360° é a consultoria digital da LcAdvisory: ele reúne "
        "os dados que você autoriza (contas, Imposto de Renda, "
        "investimentos, patrimônio, recebíveis, relatórios e "
        "planejamentos) e transforma isso em diagnóstico, relatório "
        "de crédito/risco e plano de ação."),
    "para_que_serve": (
        "Serve para enxergar sua empresa ou sua vida financeira por "
        "inteiro: rating estimado, capacidade de pagamento, estimativa "
        "de lucro, planejamento financeiro e fiscal, sucessão "
        "patrimonial e metas — com os itens considerados escritos no "
        "relatório, sem número inventado."),
    "beneficios": [
        "Relatório completo para apresentar a banco/parceiro com mais credibilidade.",
        "Clareza do que falta comprovar para melhorar seu nível e seu rating.",
        "Planejamento financeiro, fiscal e sucessório no mesmo lugar.",
        "Você autoriza cada uso dos dados (LGPD) e pode revogar.",
    ],
    "niveis": {
        "BRONZE": "Relatório simples, sem conexões validadas; itens a confirmar.",
        "PRATA": "Fontes parciais comprovadas, como extrato bancário e investimentos.",
        "OURO": "Comprovações completas: extrato, Imposto de Renda, investimentos, patrimônio (imóvel/veículo), recebíveis e relatórios/planejamento, com cópias anexadas no relatório.",
    },
    "apie": (
        "APIE — Análise do Perfil do Investidor Empresário: ao "
        "habilitar o EDRAS 360° você responde o questionário do "
        "seu perfil (objetivo, horizonte, risco, liquidez, "
        "conhecimento, endividamento, dependência do negócio, "
        "crescimento/alavancagem e sucessão). Sem a APIE vigente "
        "(validade de 2 anos), o diagnóstico fica incompleto, "
        "sem recomendação de investimento e sem rating."),
    "validacao": (
        "Prata e Ouro só valem depois do termo LGPD da elevação e da "
        "validação do administrador. Veja os Relatórios exemplos "
        "Ouro, Prata e Bronze no menu para conhecer o padrão."),
}


def comunicado_fechado(cur, usuario_chave):
    garantir_tabelas(cur)
    cur.execute(
        "/*conf:comunicado*/ SELECT fechado_em FROM "
        "public.comunicados_usuario WHERE usuario_chave=%s "
        "AND comunicado='primeiro_acesso_edras' AND versao=%s",
        (usuario_chave, COMUNICADO_VERSAO))
    row = cur.fetchone()
    return serializar(row.get("fechado_em")) if row else None


def fechar_comunicado(cur, usuario_chave):
    garantir_tabelas(cur)
    cur.execute(
        "/*conf:fechar-comunicado*/ INSERT INTO "
        "public.comunicados_usuario (usuario_chave, comunicado, versao) "
        "VALUES (%s,'primeiro_acesso_edras',%s) "
        "ON CONFLICT (usuario_chave, comunicado, versao) DO NOTHING "
        "RETURNING fechado_em",
        (usuario_chave, COMUNICADO_VERSAO))
    row = cur.fetchone()
    if row:
        return serializar(row.get("fechado_em"))
    return comunicado_fechado(cur, usuario_chave)

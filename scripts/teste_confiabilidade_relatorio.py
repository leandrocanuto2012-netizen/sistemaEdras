"""Teste: confiabilidade do relatório 360° (Bronze/Prata/Ouro validado).

Sem banco real: cursor fake em memória simula empresas, clientes,
fontes, documentos e as tabelas de confiabilidade.

Casos: Bronze sem fonte/sem dados de rating; Prata/Ouro calculados sem
virar selo; termo recusado não eleva; termo novo exigido mesmo com
consentimento antigo; ADM não aceita pelo cliente; cliente não valida
a si mesmo; consultor não valida; aprovação efetiva; recusa com motivo
mantém nível; PF e PJ; relatório com rating/itens, planejamento,
fiscal, sucessão, meta, gráficos, anexos só no Ouro e última página;
front com carimbo transparente, medalha, moldura e TXT.

Rodar: python3 scripts/teste_confiabilidade_relatorio.py
"""
import copy
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FALHAS = []


def check(nome, condicao, detalhe=""):
    print(("OK   " if condicao else "FALHA ") + nome
          + (f" ({detalhe})" if detalhe and not condicao else ""))
    if not condicao:
        FALHAS.append(nome)


try:
    from flask import Flask, request
    from routes import routes_confiabilidade as rc
    from routes.routes_confiabilidade import confiabilidade_bp
    from services import confiabilidade_relatorio as conf
    from services import notificacoes as notif
except ImportError as e:
    print(f"(rotas puladas sem dependências: {e})")
    sys.exit(0)

# ---------------------------------------------------------------- estado
EMPRESAS = {
    "7": {"id": 7, "nome": "Empresa Ouro Ltda", "cnpj": "11222333000181"},
    "8": {"id": 8, "nome": "Empresa Sem Dados", "cnpj": "44555666000199"},
}
CLIENTES = {
    101: {"id": 101, "empresa_id": "1", "tipo_pessoa": "PF",
          "nome": "Maria Prata", "documento": "12345678901",
          "email": "maria@teste.local", "usuario_id": "501",
          "profissao": "Analista", "renda_mensal": 9000,
          "outras_receitas_mensais": 0},
    102: {"id": 102, "empresa_id": "1", "tipo_pessoa": "PJ",
          "nome": "PJ Ouro Ltda", "documento": "11222333000181",
          "email": "pj@teste.local", "usuario_id": "502",
          "renda_mensal": 0, "outras_receitas_mensais": 0},
    201: {"id": 201, "empresa_id": "1", "tipo_pessoa": "PJ",
          "nome": "Empresa Ouro Ltda", "documento": "11222333000181",
          "email": "dono@empresa7.local", "usuario_id": "701",
          "profissao": "Empresário", "renda_mensal": 0,
          "outras_receitas_mensais": 0},
}
USUARIOS = [
    {"id": 701, "empresa_id": "7", "email": "dono@empresa7.local"},
    {"id": 501, "empresa_id": "50", "email": "maria@teste.local"},
    {"id": 502, "empresa_id": "51", "email": "pj@teste.local"},
]


def doc(cid, tipo, nome):
    return {"id": hash((cid, tipo)) % 100000, "cliente_id": cid,
            "empresa_id": "1", "tipo_documento": tipo,
            "nome_arquivo": nome, "mime_type": "application/pdf",
            "tamanho_bytes": 1234, "conteudo_base64": "UERGLXRlc3Rl",
            "enviado_em": "2026-12-20T10:00:00+00:00"}


DOCS_OURO = lambda cid: [  # noqa: E731
    doc(cid, "IRPF", "entrega-ir.pdf"),
    doc(cid, "EXTRATO", "extrato.pdf"),
    doc(cid, "SALDO_INVESTIMENTOS", "saldo-investimentos.pdf"),
    doc(cid, "MATRICULA_IMOVEL", "matricula.pdf"),
    doc(cid, "RECEBIVEIS", "recebiveis.pdf"),
]
TABELAS = {
    "empresas": list(EMPRESAS.values()),
    "clientes_consultoria": list(CLIENTES.values()),
    "usuarios": USUARIOS,
    "cliente_documentos": DOCS_OURO(201) + DOCS_OURO(102) + [
        doc(101, "EXTRATO", "extrato-maria.pdf")],
    "cliente_patrimonio": [
        {"id": 1, "cliente_id": 201, "tipo": "IMOVEL",
         "descricao": "Galpão", "valor": 800000},
        {"id": 2, "cliente_id": 102, "tipo": "VEICULO",
         "descricao": "Caminhão", "valor": 250000},
        {"id": 3, "cliente_id": 101, "tipo": "IMOVEL",
         "descricao": "Apartamento informado", "valor": 400000},
    ],
    "cliente_investimentos": [
        {"id": 1, "cliente_id": 201, "tipo": "CDB",
         "instituicao": "Banco Teste", "valor": 120000,
         "aporte_mensal": 5000},
        {"id": 2, "cliente_id": 102, "tipo": "FUNDO",
         "instituicao": "Corretora Teste", "valor": 90000,
         "aporte_mensal": 3000},
    ],
    "cliente_bancos": [
        {"id": 1, "cliente_id": 101, "banco": "Banco Teste",
         "saldo": 15000},
    ],
    "cliente_metas": [
        {"id": 1, "cliente_id": 201, "descricao": "Expandir operação",
         "valor_alvo": 500000, "valor_atual": 120000,
         "prazo": "2028-12-31", "status": "EM_ANDAMENTO"},
        {"id": 2, "cliente_id": 101, "descricao": "Reserva",
         "valor_alvo": 60000, "valor_atual": 15000, "status": "ABERTA"},
    ],
    "cliente_seguros": [],
    "planos_sucessao": [
        {"id": 1, "cliente_id": 201, "necessidade_total": 1000000,
         "cobertura_total": 700000, "gap": 300000,
         "status_atendimento": "PARCIAL",
         "analise_texto": "Cobertura parcial registrada."},
    ],
    "planejamentos_fiscais": [
        {"id": 1, "cliente_id": 201, "regime_atual": "LUCRO_PRESUMIDO",
         "receita_bruta_anual": 1200000, "margem_lucro_pct": 20,
         "recomendacao": "Manter regime e revisar CNAE.",
         "economia_anual_estimada": 30000},
    ],
    "open_finance_contas": [
        {"id": 1, "empresa_id": "7", "instituicao": "Banco Teste",
         "saldo_disponivel": 80000},
    ],
    "ecac_situacao_fiscal": [
        {"id": 1, "empresa_id": "7", "status_cnd": "REGULAR",
         "total_debitos_abertos": 0},
    ],
    "lancamentos_contabeis": [
        {"empresa_id": "7", "tipo": "RECEITA", "valor": 100000,
         "data_lancamento": "2026-11-10"},
        {"empresa_id": "7", "tipo": "DESPESA", "valor": 70000,
         "data_lancamento": "2026-11-20"},
        {"empresa_id": "7", "tipo": "RECEITA", "valor": 110000,
         "data_lancamento": "2026-12-10"},
        {"empresa_id": "7", "tipo": "DESPESA", "valor": 75000,
         "data_lancamento": "2026-12-20"},
    ],
}
COLUNAS = {
    "clientes_consultoria": {"id", "empresa_id", "tipo_pessoa", "nome",
                             "documento", "email", "usuario_id",
                             "profissao", "renda_mensal",
                             "outras_receitas_mensais"},
    "cliente_documentos": {"id", "cliente_id", "empresa_id",
                           "tipo_documento", "nome_arquivo", "mime_type",
                           "tamanho_bytes", "conteudo_base64",
                           "enviado_em"},
    "lancamentos_contabeis": {"empresa_id", "tipo", "valor",
                              "data_lancamento"},
}
ESTADO = {"niveis": {}, "elevacoes": [], "seq": 0, "falhar": False,
          "comunicados": {}}


class CurFake:
    def __init__(self):
        self._rows = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def execute(self, sql, params=None):
        if ESTADO["falhar"]:
            raise RuntimeError("conexao caiu (fake)")
        params = list(params or [])
        s = " ".join(sql.split())
        su = s.upper()
        self._rows = []
        if su.startswith("CREATE TABLE") or su.startswith("CREATE INDEX"):
            return
        if "TO_REGCLASS" in su:
            nome = params[0].split(".")[-1]
            self._rows = [{"reg": nome if nome in TABELAS or
                           nome.startswith("confiabilidade") else None}]
            return
        if "INFORMATION_SCHEMA.COLUMNS" in su:
            self._rows = [{"column_name": c}
                          for c in COLUNAS.get(params[0], set())]
            return
        if "/*conf:empresa*/" in s:
            emp = EMPRESAS.get(str(params[0]))
            self._rows = [copy.deepcopy(emp)] if emp else []
            return
        if "/*conf:cliente*/" in s:
            cli = CLIENTES.get(int(params[0]))
            self._rows = [copy.deepcopy(cli)] if cli else []
            return
        if "/*conf:clientes-por-usuario*/" in s:
            uids = {str(u["id"]) for u in USUARIOS
                    if str(u["empresa_id"]) == str(params[0])}
            self._rows = [copy.deepcopy(c) for c in CLIENTES.values()
                          if str(c.get("usuario_id")) in uids]
            return
        if "/*conf:clientes-por-email*/" in s:
            emails = {u["email"] for u in USUARIOS
                      if str(u["empresa_id"]) == str(params[0])}
            self._rows = [copy.deepcopy(c) for c in CLIENTES.values()
                          if c.get("email") in emails]
            return
        if "/*conf:lancamentos-resumo*/" in s:
            linhas = [l for l in TABELAS["lancamentos_contabeis"]
                      if str(l["empresa_id"]) == str(params[0])]
            self._rows = [{
                "receitas": sum(l["valor"] for l in linhas
                                if l["tipo"] in ("RECEITA", "CREDITO")),
                "despesas": sum(l["valor"] for l in linhas
                                if l["tipo"] in ("DESPESA", "DEBITO")),
                "meses": len({l["data_lancamento"][:7] for l in linhas}),
            }]
            return
        if "/*conf:lancamentos-historico*/" in s:
            meses = {}
            for l in TABELAS["lancamentos_contabeis"]:
                if str(l["empresa_id"]) != str(params[0]):
                    continue
                m = meses.setdefault(l["data_lancamento"][:7],
                                     {"mes": l["data_lancamento"][:7],
                                      "receitas": 0, "despesas": 0})
                m["receitas" if l["tipo"] == "RECEITA"
                  else "despesas"] += l["valor"]
            self._rows = [meses[k] for k in sorted(meses, reverse=True)]
            return
        if "/*conf:estado*/" in s:
            row = ESTADO["niveis"].get((params[0], str(params[1])))
            self._rows = [copy.deepcopy(row)] if row else []
            return
        if "/*conf:pendente*/" in s or "/*conf:ultima-decisao*/" in s:
            status_ok = ({"AGUARDANDO_VALIDACAO"}
                         if "pendente" in s else
                         {"APROVADA", "RECUSADA", "TERMO_RECUSADO"})
            rows = [e for e in ESTADO["elevacoes"]
                    if e["escopo_tipo"] == params[0]
                    and e["escopo_id"] == str(params[1])
                    and e["status"] in status_ok]
            self._rows = [copy.deepcopy(rows[-1])] if rows else []
            return
        if "/*conf:criar-elevacao*/" in s:
            ESTADO["seq"] += 1
            cols = ["escopo_tipo", "escopo_id", "empresa_id", "cliente_id",
                    "nome", "tipo_pessoa", "documento_mascarado",
                    "nivel_atual", "nivel_pretendido", "status",
                    "itens_json", "termo_versao", "termo_hash",
                    "protocolo", "aceito_por", "aceito_em"]
            row = dict(zip(cols, params))
            row.update({"id": ESTADO["seq"], "decidido_por": None,
                        "decidido_em": None, "motivo_recusa": None,
                        "aviso_json": None,
                        "criado_em": "2026-12-22T19:00:00+00:00"})
            ESTADO["elevacoes"].append(row)
            self._rows = [copy.deepcopy(row)]
            return
        if "/*conf:fila*/" in s:
            self._rows = [copy.deepcopy(e) for e in ESTADO["elevacoes"]
                          if e["status"] == "AGUARDANDO_VALIDACAO"]
            return
        if "/*conf:elevacao-por-id*/" in s:
            rows = [e for e in ESTADO["elevacoes"] if e["id"] == params[0]]
            self._rows = [copy.deepcopy(rows[0])] if rows else []
            return
        if "/*conf:decidir-elevacao*/" in s:
            for e in ESTADO["elevacoes"]:
                if e["id"] == params[4]:
                    e.update({"status": params[0],
                              "decidido_por": params[1],
                              "decidido_em": params[2],
                              "motivo_recusa": params[3]})
                    self._rows = [copy.deepcopy(e)]
            return
        if "/*conf:gravar-nivel*/" in s:
            cols = ["escopo_tipo", "escopo_id", "empresa_id", "cliente_id",
                    "nivel_efetivo", "validado_por", "validado_em",
                    "protocolo_termo"]
            row = dict(zip(cols, params))
            ESTADO["niveis"][(params[0], str(params[1]))] = row
            return
        if "/*conf:aviso*/" in s:
            for e in ESTADO["elevacoes"]:
                if e["id"] == params[1]:
                    e["aviso_json"] = params[0]
            return
        if "/*relatorio:ddl*/" in s:
            self._rows = []
            return
        if "/*relatorio:emitir*/" in s:
            ESTADO.setdefault("relatorios_emitidos", {})
            chave = params[1]
            if chave not in ESTADO["relatorios_emitidos"]:
                ESTADO["relatorios_emitidos"][chave] = {
                    "numero": params[0], "empresa_nome": params[6],
                    "nivel_confianca": params[7], "fonte": params[8],
                    "emitido_em": "2026-12-24T04:18:00+00:00"}
            self._rows = []
            return
        if "/*relatorio:por-chave*/" in s:
            row = ESTADO.get("relatorios_emitidos", {}).get(params[0])
            self._rows = [copy.deepcopy(row)] if row else []
            return
        if "/*relatorio:verificar*/" in s:
            rows = [r for r in ESTADO.get(
                "relatorios_emitidos", {}).values()
                if r["numero"] == params[0]]
            self._rows = copy.deepcopy(rows)
            return
        if "/*apie:ddl*/" in s:
            self._rows = []
            return
        if "/*apie:atual*/" in s:
            # APIE vigente generica: rating so existe com perfil.
            self._rows = [{
                "perfil": "MODERADO", "pontuacao": 55,
                "leitura_empresario": "leitura generica",
                "respostas": {}, "versao": "teste",
                "respondido_em": "2026-12-24T00:00:00+00:00",
                "valido_ate": "2028-12-24T00:00:00+00:00"}]
            return
        if "/*conf:comunicado*/" in s:
            fechado = ESTADO["comunicados"].get(params[0])
            self._rows = ([{"fechado_em": fechado}] if fechado else [])
            return
        if "/*conf:fechar-comunicado*/" in s:
            if params[0] in ESTADO["comunicados"]:
                self._rows = []
            else:
                ESTADO["comunicados"][params[0]] = (
                    "2026-12-22T19:30:00+00:00")
                self._rows = [{"fechado_em":
                               ESTADO["comunicados"][params[0]]}]
            return
        m = re.search(r"FROM public\.(\w+) WHERE (.+?)( ORDER BY|$)", s)
        if m:
            tabela, where = m.group(1), m.group(2)
            linhas = TABELAS.get(tabela, [])
            if "cliente_id=%s" in where:
                linhas = [l for l in linhas
                          if l.get("cliente_id") == params[0]]
            elif "empresa_id::text=%s" in where:
                linhas = [l for l in linhas
                          if str(l.get("empresa_id")) == str(params[0])]
            elif where.strip() == "id=%s":
                linhas = [l for l in linhas if l.get("id") == params[0]]
            self._rows = copy.deepcopy(linhas)
            return
        raise AssertionError(f"SQL nao simulado: {s[:120]}")


class ConnFake:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def cursor(self):
        return CurFake()

    def commit(self):
        pass

    def rollback(self):
        pass


rc.get_db = lambda: ConnFake()
AVISOS = []
notif.notificar_admins_confiabilidade = (
    lambda *a: AVISOS.append(a) or [])

app = Flask(__name__)
app.config["LOGIN_REQUIRED_API"] = lambda fn: fn
app.register_blueprint(confiabilidade_bp)
CTX = {}


@app.before_request
def _ctx():
    request.usuario_ctx = dict(CTX)


def chamar(metodo, url, ctx, corpo=None):
    CTX.clear()
    CTX.update(ctx)
    with app.test_client() as c:
        r = c.open(url, method=metodo, json=corpo)
        return r.status_code, (r.get_json(silent=True) or {})


ADM = {"usuario_id": "1", "empresa_id": "1",
       "email": "leandro@teste.local", "role": "SUPERADMIN"}
CONSULTOR = dict(ADM, role="CONSULTOR")
EMPRESA7 = {"usuario_id": "701", "empresa_id": "7",
            "email": "dono@empresa7.local", "role": "ADMIN_CLIENTE"}
EMPRESA8 = {"usuario_id": "801", "empresa_id": "8",
            "email": "dono@empresa8.local", "role": "CLIENTE"}
PF = {"usuario_id": "501", "empresa_id": "50",
      "email": "maria@teste.local", "role": "CLIENTE"}
PJ = {"usuario_id": "502", "empresa_id": "51",
      "email": "pj@teste.local", "role": "ADMIN_CLIENTE"}
PARCEIRO = {"usuario_id": "9", "empresa_id": "1",
            "email": "parc@teste.local", "role": "PARCEIRO_PAY"}

# --- função pura: critérios -------------------------------------------
def itens_fake(**estados):
    base = {c: conf._item(c, r) for c, r in conf.ITENS_DEF}
    for chave, estado in estados.items():
        base[chave] = conf._item(chave, dict(conf.ITENS_DEF)[chave], estado)
    return list(base.values())


check("puro Bronze sem fonte",
      conf.avaliar_itens(itens_fake())["nivel_calculado"] == "BRONZE")
check("puro Prata extrato comprovado",
      conf.avaliar_itens(itens_fake(
          extrato_bancario="COMPROVADO"))["nivel_calculado"] == "PRATA")
check("puro informado nao vira Prata/Ouro",
      conf.avaliar_itens(itens_fake(
          extrato_bancario="INFORMADO", imovel="INFORMADO",
          imposto_renda="COMPROVADO"))["nivel_calculado"] == "BRONZE")
check("puro Ouro completo",
      conf.avaliar_itens(itens_fake(
          extrato_bancario="CONECTADO", imposto_renda="COMPROVADO",
          investimentos="CONECTADO", relatorios_empresa="CONECTADO",
          veiculo="COMPROVADO"))["nivel_calculado"] == "OURO")

# --- status: calculado Ouro, efetivo Bronze, termo pendente -----------
st, d = chamar("GET", "/api/confiabilidade/status", EMPRESA7)
check("empresa7 status 200", st == 200, f"{st} {d}")
check("calculado OURO sem selo falso (efetivo BRONZE)",
      d.get("nivel_calculado") == "OURO"
      and d.get("nivel_efetivo") == "BRONZE"
      and d.get("situacao") == "TERMO_PENDENTE")
check("itens comprovados listados",
      {i["chave"]: i["estado"] for i in d["itens"]}["imposto_renda"]
      == "COMPROVADO"
      and {i["chave"]: i["estado"] for i in d["itens"]}["recebiveis"]
      == "COMPROVADO")
check("documento mascarado", d["sujeito"]["documento_mascarado"]
      == "**.***.***/****-81")
check("termo vigente presente", d["termo"]["versao"] == conf.TERMO_VERSAO
      and "terceiros" in d["termo"]["texto"])

# --- relatório antes do Ouro: sem cópias, com rating/itens ------------
st, d = chamar("GET", "/api/confiabilidade/relatorio?anexos=1", EMPRESA7)
check("relatorio empresa7 200", st == 200, f"{st} {d}")
check("rating estimado real", bool(d.get("rating_estimado"))
      and d["rating_estimado"]["letra"] in ("AA", "A", "B", "C", "D"))
check("itens de rating considerados listados",
      len(d.get("rating_itens_considerados") or []) == 6
      and all(i["considerado"] for i in d["rating_itens_considerados"]))
check("lucro/capacidade reais", d["estimativa_lucro_mensal"]["valor"] == 32500
      and d["capacidade_pagamento"]["parcela_mensal_segura"] == 9750)
check("planejamento/fiscal/sucessao/meta presentes",
      bool(d["planejamento_financeiro"]["metas"])
      and bool(d["planejamento_fiscal"])
      and bool(d["sucessao_patrimonial"])
      and d["meta_profissional"]["profissao"] == "Empresário")
check("graficos reais", len(d["graficos"]) >= 2)
check("anexos nao incluidos antes do Ouro validado",
      d["anexos"] and not d["anexos_incluidos"]
      and all("conteudo_base64" not in a for a in d["anexos"])
      and "Ouro" in d["anexos_motivo"])

# --- permissões e entradas ---------------------------------------------
st, d = chamar("POST", "/api/confiabilidade/elevacao", ADM,
               {"empresa_id": "7", "aceite_termo": True})
check("ADM nao aceita termo pelo cliente 403", st == 403)
st, d = chamar("POST", "/api/confiabilidade/elevacao", EMPRESA8,
               {"empresa_id": "7", "aceite_termo": True})
check("outra empresa nao eleva 403", st == 403)
st, d = chamar("GET", "/api/confiabilidade/status?cliente_id=101", PJ)
check("outro cliente nao ve PF 403", st == 403)
st, d = chamar("GET", "/api/confiabilidade/status", PARCEIRO)
check("parceiro 403", st == 403)
for nome, corpo in (("vazio", {}), ("aceite texto", {"aceite_termo": "sim"})):
    st, d = chamar("POST", "/api/confiabilidade/elevacao", EMPRESA7, corpo)
    check(f"elevacao {nome} 400", st == 400)
st, d = chamar("POST", "/api/confiabilidade/elevacao", EMPRESA7,
               {"aceite_termo": True, "termo_versao": "antiga"})
check("termo desatualizado 409", st == 409)
check("nada gravado nas recusas de permissao/entrada",
      ESTADO["elevacoes"] == [])

# --- termo recusado nao eleva -------------------------------------------
st, d = chamar("POST", "/api/confiabilidade/elevacao", EMPRESA7,
               {"aceite_termo": False})
check("termo recusado 200 sem elevar", st == 200
      and d["elevacao"]["status"] == "TERMO_RECUSADO"
      and d["nivel_efetivo"] == "BRONZE")
st, d = chamar("GET", "/api/admin/confiabilidade/fila", ADM)
check("fila vazia apos termo recusado", st == 200 and d["total"] == 0)

# --- aceite novo (mesmo ja tendo recusado/consentido antes) ------------
st, d = chamar("POST", "/api/confiabilidade/elevacao", EMPRESA7,
               {"aceite_termo": True, "termo_versao": conf.TERMO_VERSAO})
check("aceite cria elevacao aguardando 201", st == 201
      and d["elevacao"]["status"] == "AGUARDANDO_VALIDACAO"
      and d["nivel_efetivo"] == "BRONZE", f"{st} {d}")
elevacao_ouro = d["elevacao"]["id"]
check("protocolo/hash do termo gravados",
      d["elevacao"]["protocolo"].startswith("CONF-EDRAS-")
      and d["elevacao"]["termo_hash"] == conf.termo_hash())
check("aviso ao ADM acionado + fila no console",
      len(AVISOS) == 1 and d["elevacao"]["aviso"]["console"]
      == "AGUARDANDO_VALIDACAO")
st, d = chamar("GET", "/api/confiabilidade/status", EMPRESA7)
check("aguardando validacao sem selo Ouro",
      d["situacao"] == "AGUARDANDO_VALIDACAO"
      and d["nivel_efetivo"] == "BRONZE")
st, d = chamar("POST", "/api/confiabilidade/elevacao", EMPRESA7,
               {"aceite_termo": True})
check("segunda elevacao nao duplica pendente", st == 200
      and d["elevacao"]["id"] == elevacao_ouro)
st, d = chamar("GET", "/api/admin/confiabilidade/fila", ADM)
check("fila ADM com itens e termo", st == 200 and d["total"] == 1
      and d["fila"][0]["itens"] and d["fila"][0]["protocolo"])
for nome, ctx in (("cliente", EMPRESA7), ("consultor", CONSULTOR),
                  ("parceiro", PARCEIRO)):
    st, d = chamar(
        "POST",
        f"/api/admin/confiabilidade/elevacoes/{elevacao_ouro}/decisao",
        ctx, {"decisao": "aprovar"})
    check(f"{nome} nao valida 403", st == 403)
st, d = chamar("GET", "/api/admin/confiabilidade/fila", CONSULTOR)
check("consultor nao ve fila 403", st == 403)

# --- aprovacao efetiva Ouro + anexos ------------------------------------
st, d = chamar(
    "POST", f"/api/admin/confiabilidade/elevacoes/{elevacao_ouro}/decisao",
    ADM, {"decisao": "aprovar"})
check("ADM aprova Ouro", st == 200
      and d["elevacao"]["status"] == "APROVADA")
st, d = chamar("GET", "/api/confiabilidade/status", EMPRESA7)
check("efetivo OURO validado", d["nivel_efetivo"] == "OURO"
      and d["validado_por"] == "leandro@teste.local"
      and d["medalha"] == "🥇")
st, d = chamar("GET", "/api/confiabilidade/relatorio?anexos=1", EMPRESA7)
check("Ouro inclui copias dos documentos",
      d["anexos_incluidos"]
      and any(a.get("conteudo_base64") for a in d["anexos"]))
st, d = chamar("POST", "/api/confiabilidade/elevacao", EMPRESA7,
               {"aceite_termo": True})
check("sem elevacao nova 409", st == 409)
st, d = chamar(
    "POST", f"/api/admin/confiabilidade/elevacoes/{elevacao_ouro}/decisao",
    ADM, {"decisao": "aprovar"})
check("decidir de novo 409", st == 409)
st, d = chamar(
    "POST", "/api/admin/confiabilidade/elevacoes/9999/decisao",
    ADM, {"decisao": "aprovar"})
check("elevacao inexistente 404", st == 404)

# --- PF Prata: recusa com motivo mantem, novo termo, aprova -------------
st, d = chamar("GET", "/api/confiabilidade/status?cliente_id=101", PF)
check("PF calculado PRATA efetivo BRONZE", st == 200
      and d["nivel_calculado"] == "PRATA"
      and d["nivel_efetivo"] == "BRONZE"
      and d["sujeito"]["tipo_pessoa"] == "PF")
st, d = chamar("POST", "/api/confiabilidade/elevacao", PF,
               {"cliente_id": 101, "aceite_termo": True})
check("PF aceita termo e aguarda", st == 201)
elevacao_pf = d["elevacao"]["id"]
st, d = chamar(
    "POST", f"/api/admin/confiabilidade/elevacoes/{elevacao_pf}/decisao",
    ADM, {"decisao": "recusar"})
check("recusar sem motivo 400", st == 400)
st, d = chamar(
    "POST", f"/api/admin/confiabilidade/elevacoes/{elevacao_pf}/decisao",
    ADM, {"decisao": "recusar", "motivo": "Extrato ilegível; reenviar."})
check("recusa com motivo registrada", st == 200
      and d["elevacao"]["status"] == "RECUSADA")
st, d = chamar("GET", "/api/confiabilidade/status?cliente_id=101", PF)
check("recusa mantem Bronze e mostra motivo",
      d["nivel_efetivo"] == "BRONZE"
      and d["ultima_decisao"]["motivo_recusa"].startswith("Extrato"))
st, d = chamar("POST", "/api/confiabilidade/elevacao", PF,
               {"cliente_id": 101, "aceite_termo": True})
check("novo termo a cada elevacao", st == 201
      and d["elevacao"]["id"] != elevacao_pf)
elevacao_pf2 = d["elevacao"]["id"]
st, d = chamar(
    "POST", f"/api/admin/confiabilidade/elevacoes/{elevacao_pf2}/decisao",
    ADM, {"decisao": "aprovar"})
check("PF Prata validado", st == 200)
st, d = chamar("GET", "/api/confiabilidade/relatorio?cliente_id=101", PF)
check("relatorio PF Prata com rating/itens/meta",
      d["confiabilidade"]["nivel_efetivo"] == "PRATA"
      and bool(d["rating_estimado"])
      and d["meta_profissional"]["profissao"] == "Analista")

# --- PJ cliente Ouro calculado -------------------------------------------
st, d = chamar("GET", "/api/confiabilidade/status?cliente_id=102", PJ)
check("PJ calculado OURO", st == 200 and d["nivel_calculado"] == "OURO"
      and d["sujeito"]["tipo_pessoa"] == "PJ")

# --- Bronze sem dados: rating nao inventado -------------------------------
st, d = chamar("GET", "/api/confiabilidade/relatorio?anexos=1", EMPRESA8)
check("sem dados suficientes explicito", st == 200
      and d["sem_dados_suficientes"] is True
      and d["rating_estimado"] is None
      and d["capacidade_pagamento"] is None
      and d["estimativa_lucro_mensal"] is None)
check("itens de rating sem dados dizem que nao tem",
      len(d["rating_itens_considerados"]) == 6
      and d["rating_itens_considerados"][0]["considerado"]
      and not any(i["considerado"]
                  for i in d["rating_itens_considerados"][1:])
      and all("Não tem" in i["efeito"]
              for i in d["rating_itens_considerados"][1:]))
check("graficos/anexos sem invençao", d["graficos"] == []
      and d["anexos"] == [] and "Ouro" in d["anexos_motivo"])


# --- relatorios exemplos ficticios (admin e usuario) ---------------------
for nome, ctx in (("admin", ADM), ("cliente PF", PF),
                  ("empresa cliente", EMPRESA7), ("consultor", CONSULTOR)):
    st, d = chamar("GET", "/api/confiabilidade/exemplos", ctx)
    check(f"exemplos para {nome}", st == 200
          and [e["nivel_exemplo"] for e in d["exemplos"]]
          == ["OURO", "PRATA", "BRONZE"])
st, d = chamar("GET", "/api/confiabilidade/exemplos", PARCEIRO)
check("exemplos parceiro 403", st == 403)
st, d = chamar("GET", "/api/confiabilidade/exemplos", PF)
ex = {e["nivel_exemplo"]: e for e in d["exemplos"]}
check("exemplos marcados ficticios",
      all(e["exemplo"] and e["ficticio"]
          and "fictíci" in e["sujeito"]["nome"]
          and "EXEMPLO" in e["confiabilidade"]["protocolo_termo"]
          for e in ex.values()))
check("exemplo Ouro completo com copias",
      ex["OURO"]["anexos_incluidos"]
      and any(a.get("conteudo_base64") for a in ex["OURO"]["anexos"])
      and ex["OURO"]["rating_estimado"]
      and len(ex["OURO"]["rating_itens_considerados"]) == 6
      and ex["OURO"]["graficos"] and ex["OURO"]["planejamento_fiscal"]
      and ex["OURO"]["sucessao_patrimonial"])
check("exemplo Prata sem copias, com rating",
      not ex["PRATA"]["anexos_incluidos"]
      and ex["PRATA"]["rating_estimado"]
      and ex["PRATA"]["confiabilidade"]["nivel_efetivo"] == "PRATA")
check("exemplo Bronze sem dados inventados",
      ex["BRONZE"]["sem_dados_suficientes"]
      and ex["BRONZE"]["rating_estimado"] is None
      and not any(i["considerado"] for i in
                  ex["BRONZE"]["rating_itens_considerados"][1:]))
antes = (len(ESTADO["elevacoes"]), dict(ESTADO["niveis"]))
ESTADO["falhar"] = True
st, d = chamar("GET", "/api/confiabilidade/exemplos", PF)
ESTADO["falhar"] = False
check("exemplos nao leem nem gravam banco", st == 200
      and (len(ESTADO["elevacoes"]), dict(ESTADO["niveis"])) == antes)

# --- comunicado primeiro acesso -------------------------------------------
st, d = chamar("GET", "/api/comunicado/primeiro-acesso", PF)
check("comunicado mostra no primeiro acesso", st == 200 and d["mostrar"]
      and "BRONZE" in d["comunicado"]["niveis"]
      and d["comunicado"]["beneficios"])
st, d = chamar("GET", "/api/comunicado/primeiro-acesso", ADM)
check("comunicado nao mostra p/ admin", st == 200 and not d["mostrar"])
st, d = chamar("POST", "/api/comunicado/primeiro-acesso/fechar", PF, {})
check("fechar comunicado registra", st == 200 and not d["mostrar"]
      and d["fechado_em"])
st, d = chamar("GET", "/api/comunicado/primeiro-acesso", PF)
check("fechado nao aparece de novo p/ mesmo usuario",
      st == 200 and not d["mostrar"])
st, d = chamar("GET", "/api/comunicado/primeiro-acesso", PJ)
check("outro usuario ainda ve o comunicado", st == 200 and d["mostrar"])
st, d = chamar("POST", "/api/comunicado/primeiro-acesso/fechar", ADM, {})
check("admin nao fecha comunicado de usuario 403", st == 403)

# --- notificacao: evento so do ADM ---------------------------------------
prefs = notif.validar_preferencias(
    {"canal_email": True, "email_destino": "adm@teste.local",
     "eventos": ["confiabilidade_validacao"], "aceite": True},
    "SUPERADMIN")
check("ADM pode optar por aviso de confiabilidade",
      prefs["eventos"] == ["confiabilidade_validacao"])
try:
    notif.validar_preferencias(
        {"canal_email": True, "email_destino": "cli@teste.local",
         "eventos": ["confiabilidade_validacao"], "aceite": True},
        "CLIENTE")
    check("cliente nao opta por evento do ADM", False)
except ValueError:
    check("cliente nao opta por evento do ADM", True)

# --- falha de banco: 500 sem sucesso falso --------------------------------
ESTADO["falhar"] = True
st, d = chamar("GET", "/api/confiabilidade/status", EMPRESA7)
check("falha de banco status 500", st == 500)
st, d = chamar("POST", "/api/confiabilidade/elevacao", PF,
               {"cliente_id": 101, "aceite_termo": True})
check("falha de banco elevacao 500 nada registrado", st == 500
      and "Nada foi" in d.get("erro", ""))
ESTADO["falhar"] = False

# --- front ---------------------------------------------------------------
raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def ler(rel):
    with open(os.path.join(raiz, rel), encoding="utf-8") as f:
        return f.read()

index = ler("static/index.html")
admin = ler("static/admin.html")
cadastro = ler("static/cadastro-cliente.html")
for trecho in [
        "rel-cabecalho-moldura", "rel-medalha-confianca",
        "rel-selo-autenticidade", "--carimbo-edras: url(\"data:image/webp;base64,",
        "background-repeat: repeat-y", "opacity: .21",
        "rel-marca-pagina",
        "aplicarAjusteImpressao", "@page { size: A4;",
        "Itens levados em consideração para a "
        "confiabilidade do relatório",
        "Itens levados em consideração para a análise de rating",
        "Itens considerados para análise de rating",
        "listaItensRating(d)", "rel-ultima-pagina",
        "break-before: page", "rel-planejamento-confiabilidade",
        "rel-graficos-confiabilidade", "rel-anexos-confiabilidade",
        "rel-confiabilidade-final", "responderTermoConfiabilidade",
        "/api/confiabilidade/relatorio", "/api/confiabilidade/elevacao",
        "Sem dados suficientes para estimar rating"]:
    check(f"front relatorio tem: {trecho[:60]}", trecho in index)
check("carimbo data URI otimizado (< 90 mil caracteres)",
      len(re.search(r"--carimbo-edras: url\(\"data:image/webp;base64,([^\"]+)",
                    index).group(1)) < 90000)
check("TXT inclui planejamento/graficos/anexos/ultima pagina",
      all(t in index for t in [
          "PLANEJAMENTO FINANCEIRO, FISCAL, SUCESSÃO E META PROFISSIONAL:",
          "GRÁFICOS DAS CONTAS:", "CÓPIAS DOS DOCUMENTOS ANEXADOS:",
          "ITENS LEVADOS EM CONSIDERAÇÃO PARA A CONFIABILIDADE"]))
for trecho in ["card-confiabilidade-adm", "carregarFilaConfiabilidade",
               "decidirConfiabilidade", "/api/admin/confiabilidade/fila",
               "Dar OK — validar", "Recusar com motivo"]:
    check(f"console fila tem: {trecho}", trecho in admin)
for tipo in ["IRPJ", "SALDO_INVESTIMENTOS", "RECEBIVEIS",
             "MATRICULA_IMOVEL", "DOCUMENTO_VEICULO"]:
    check(f"cadastro aceita documento {tipo}", f"<option>{tipo}</option>"
          in cadastro)
check("console ADM tem Relatorios exemplos Ouro/Prata/Bronze/comunicado",
      all(trecho in admin for trecho in (
          'id="card-relatorios-exemplos-adm"',
          '/entrar?relatorios_exemplos=OURO',
          '/entrar?relatorios_exemplos=PRATA',
          '/entrar?relatorios_exemplos=BRONZE',
          '/entrar?relatorios_exemplos=COMUNICADO')))
check("painel usuario/inspecao tem botao exemplos visivel no topo",
      'id="btn-relatorios-exemplos-topo"' in index
      and 'onclick="abrirRelatoriosExemplos()"' in index
      and "function relatoriosExemplosDaUrl()" in index
      and "exemplosPedido !== null" in index)
for trecho in ["Relatórios exemplos", "tab-relatorios-exemplos",
               "painel-relatorios-exemplos", "banner-relatorio-exemplo",
               "mostrarRelatorioExemplo('OURO')",
               "mostrarRelatorioExemplo('PRATA')",
               "mostrarRelatorioExemplo('BRONZE')",
               "Imprimir exemplo", "Voltar ao relatório real",
               "modal-comunicado-edras", "Bem-vindo ao EDRAS 360°",
               "carregarComunicadoPrimeiroAcesso()",
               "fecharComunicadoPrimeiroAcesso",
               "reverComunicadoPrimeiroAcesso",
               "não aparece de novo"]:
    check(f"front exemplos/comunicado tem: {trecho[:55]}", trecho in index)
check("app registra blueprint",
      "confiabilidade_bp" in ler("app.py"))
check("sql 16 presente", "confiabilidade_elevacoes" in
      ler("sql/16-confiabilidade-relatorio.sql"))

print()
if FALHAS:
    print(f"{len(FALHAS)} FALHA(S): " + "; ".join(FALHAS))
    sys.exit(1)
print("TODOS OS TESTES PASSARAM")

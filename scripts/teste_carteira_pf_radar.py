"""Regressao Console ADM: empresas + PF no radar e inspecao leve.

Pedido Leandro 22/12/2026: PF aparece para mandar ao 360, empresas
(inclusive Assados/Empresa Teste) aparecem na Carteira/Radar, e abrir
o 360 nao fica "Carregando..." para sempre nem em pop-up/janela nova:
mesma aba, busca so a empresa/PF clicada, timeout/erro com tentar de
novo e voltar ao console, sem cache velho.

Sem banco real/dado real: cursor fake em memoria + node nas funcoes
extraidas das telas reais.
Rodar: python3 scripts/teste_carteira_pf_radar.py
"""
import os
import secrets
import time
import subprocess
import sys
import tempfile
import types
from functools import wraps

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)
os.environ.setdefault(
    "SECRET_KEY", "chave-de-teste-longa-o-suficiente-0123456789")
os.environ.setdefault(
    "DATABASE_URL", "postgresql://teste:teste@localhost:5432/teste")

FALHAS = []


def check(nome, condicao, detalhe=""):
    print(("OK   " if condicao else "FALHA ") + nome
          + (f" ({detalhe})" if detalhe and not condicao else ""))
    if not condicao:
        FALHAS.append(nome)


def ler(rel):
    with open(os.path.join(RAIZ, rel), encoding="utf-8") as f:
        return f.read()


try:
    import psycopg  # noqa: F401
except ImportError:
    fake = types.ModuleType("psycopg")
    fake.connect = lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("sem banco no teste"))
    rows = types.ModuleType("psycopg.rows")
    rows.dict_row = object()
    fake.rows = rows
    sys.modules["psycopg"] = fake
    sys.modules["psycopg.rows"] = rows
try:
    import dotenv  # noqa: F401
except ImportError:
    fake_dotenv = types.ModuleType("dotenv")
    fake_dotenv.load_dotenv = lambda *a, **k: False
    sys.modules["dotenv"] = fake_dotenv

try:
    from flask import Flask, jsonify, request
    from routes import routes_consultoria as rc
except ImportError as e:
    print(f"(rotas puladas sem dependencias: {e})")
    sys.exit(0)

DOC_PF = "12345678909"          # ficticio, so para mascara
DOC_PJ = "12345678000195"       # ficticio, so para mascara
EMPRESAS = [
    {"id": "emp-assados", "nome": "Casa de Assados",
     "razao_social": "Casa de Assados", "cnpj": DOC_PJ,
     "setor_codigo": None, "status": "ATIVO",
     "created_at": "2026-12-09T20:37:00+00:00"},
    {"id": "emp-teste", "nome": "Empresa Teste Ltda",
     "razao_social": "Empresa Teste Ltda", "cnpj": DOC_PJ,
     "setor_codigo": None, "status": "ATIVO",
     "created_at": "2026-12-11T17:15:00+00:00"},
    {"id": "emp-falha", "nome": "Empresa Que Falha",
     "razao_social": "Empresa Que Falha", "cnpj": DOC_PJ,
     "setor_codigo": None, "status": "ATIVO",
     "created_at": "2026-12-12T10:00:00+00:00"},
    {"id": "emp-lca", "nome": "LcAdvisory", "razao_social": "LcAdvisory",
     "cnpj": DOC_PJ, "setor_codigo": None, "status": "ATIVO",
     "created_at": "2026-12-11T00:45:00+00:00"},
    {"id": "emp-mercado", "nome": "Mercado Exemplo Ltda",
     "razao_social": "Mercado Exemplo Ltda", "cnpj": DOC_PJ,
     "setor_codigo": None, "status": "ATIVO",
     "created_at": "2026-12-15T23:39:00+00:00"},
]
CLIENTES = [
    {"id": 7, "empresa_id": "emp-lca", "tipo_pessoa": "PF",
     "nome": "Leandro Canuto", "documento": DOC_PF,
     "email": "leandro@exemplo.com", "telefone": None, "whatsapp": None,
     "profissao": "Consultor", "empresa_trabalho": None,
     "endereco_cidade": None, "endereco_uf": None, "status": "ATIVO",
     "sem_conta": False, "usuario_id": 70, "score": 81, "risco": None,
     "renda_mensal": 9000, "outras_receitas_mensais": None,
     "patrimonio_total_declarado": 120000, "dependentes": None,
     "criado_em": "2026-12-16T10:00:00+00:00", "created_at": None},
    {"id": 6, "empresa_id": "emp-mercado", "tipo_pessoa": "PF",
     "nome": "Maria Silva", "documento": DOC_PF,
     "email": "maria@exemplo.com", "telefone": None, "whatsapp": None,
     "profissao": None, "empresa_trabalho": "Mercado Exemplo Ltda",
     "endereco_cidade": None, "endereco_uf": None, "status": "ATIVO",
     "sem_conta": False, "usuario_id": 60, "score": None, "risco": None,
     "renda_mensal": None, "outras_receitas_mensais": None,
     "patrimonio_total_declarado": None, "dependentes": None,
     "criado_em": "2026-12-15T23:39:00+00:00", "created_at": None},
    {"id": 9, "empresa_id": None, "tipo_pessoa": "PF",
     "nome": "Pessoa Sem Conta", "documento": DOC_PF,
     "email": None, "telefone": None, "whatsapp": None,
     "profissao": None, "empresa_trabalho": None,
     "endereco_cidade": None, "endereco_uf": None, "status": "NOVO",
     "sem_conta": True, "usuario_id": None, "score": None, "risco": None,
     "renda_mensal": None, "outras_receitas_mensais": None,
     "patrimonio_total_declarado": None, "dependentes": None,
     "criado_em": "2026-12-20T10:00:00+00:00", "created_at": None},
    {"id": 10, "empresa_id": "emp-lca", "tipo_pessoa": "PJ",
     "nome": "Nao Entra Como PF", "documento": DOC_PJ,
     "status": "ATIVO", "sem_conta": True, "usuario_id": None,
     "score": None, "renda_mensal": None,
     "patrimonio_total_declarado": None,
     "criado_em": "2026-12-20T11:00:00+00:00", "created_at": None},
]
VAZIO = {"ativo": False}
COLUNAS = {
    "empresas": {"id", "nome", "razao_social", "cnpj", "setor_codigo",
                 "status", "created_at"},
    "clientes_consultoria": set(CLIENTES[0]) | {"tipo_pessoa"},
    "cliente_patrimonio": {"cliente_id", "empresa_id", "valor"},
    "cliente_investimentos": {"cliente_id", "empresa_id", "valor"},
    "cliente_bancos": {"cliente_id", "empresa_id", "saldo"},
    "cliente_seguros": {"cliente_id", "empresa_id", "capital_segurado"},
    "cliente_metas": {"cliente_id", "empresa_id", "valor_alvo"},
    "cliente_documentos": {"cliente_id", "empresa_id"},
    "planos_sucessao": {"cliente_id", "empresa_id"},
    "planejamentos_fiscais": {"cliente_id", "empresa_id"},
}


class CurFake:
    def __init__(self):
        self._rows = []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        params = list(params or [])
        s = " ".join(sql.split())
        self._rows = []
        if "to_regclass" in s:
            self._rows = [{"reg": "x", "exists": True}]
        elif "information_schema.columns" in s:
            tabela = params[0] if params else ""
            cols = COLUNAS.get(tabela, set())
            if "column_name = %s" in s:
                self._rows = ([{"?column?": 1}]
                              if len(params) > 1 and params[1] in cols
                              else [])
            else:
                self._rows = [{"column_name": c} for c in cols]
        elif "SELECT id::text AS id" in s and "public.empresas" in s:
            self._rows = ([] if VAZIO["ativo"] else
                          [{"id": e["id"], "nome": e["nome"]}
                           for e in EMPRESAS])
        elif "COUNT(*) AS total FROM public.empresas" in s:
            self._rows = [{"total": 0 if VAZIO["ativo"] else len(EMPRESAS)}]
        elif "FROM public.empresas" in s:
            linhas = [] if VAZIO["ativo"] else [dict(e) for e in EMPRESAS]
            if "WHERE id::text = %s" in s:
                linhas = [e for e in linhas if e["id"] == str(params[0])]
            elif len(params) == 2:
                limite, offset = params
                linhas = linhas[offset:offset + limite]
            self._rows = linhas
        elif "FROM public.clientes_consultoria" in s:
            linhas = ([] if VAZIO["ativo"] else
                      [dict(c) for c in CLIENTES
                       if c["tipo_pessoa"] == "PF"])
            if "id = %s" in s:
                linhas = [c for c in linhas if c["id"] == params[0]]
                if "empresa_id::text = %s" in s:
                    linhas = [c for c in linhas
                              if str(c["empresa_id"]) == str(params[-1])]
            elif "empresa_id::text = %s" in s:
                linhas = [c for c in linhas
                          if str(c["empresa_id"]) == str(params[0])]
            if "COUNT(*) AS total" in s:
                self._rows = [{"total": len(linhas)}]
            else:
                if "LIMIT %s OFFSET %s" in s:
                    limite, offset = params[-2], params[-1]
                    linhas = linhas[offset:offset + limite]
                self._rows = linhas
        elif "COUNT(*) AS qtd" in s:
            # sub-recursos da PF: 1 item real de cada tipo
            if "SUM(" in s:
                self._rows = [{"qtd": 1, "total": 1000}]
            else:
                self._rows = [{"qtd": 1}]
        else:
            self._rows = []

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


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


class EngineFake:
    chamadas = 0
    atraso = 0

    def __init__(self, conn, emp_id, ini, fim):
        self.emp_id = emp_id

    def executar_diagnostico_360(self):
        EngineFake.chamadas += 1
        if EngineFake.atraso:
            time.sleep(EngineFake.atraso)
        if self.emp_id == "emp-falha":
            raise RuntimeError("diagnostico quebrou (ficticio)")
        if self.emp_id == "emp-teste":
            return {
                "dados_demonstracao": True,
                "fontes_dados": {"lancamentos_contabeis": False,
                                 "ecac": False, "open_finance": False},
                "receita_bruta": 85000, "margem_liquida": 20,
                "score_geral": 76,
                "open_finance": {"saldo_consolidado": 42800,
                                 "cet_medio_am": 1.89},
                "ecac": {"total_debitos_abertos": 0,
                         "status_cnd": "REGULAR"},
                "nivel_confianca": {"nivel": "BRONZE"},
            }
        return {
            "dados_demonstracao": False,
            "fontes_dados": {"lancamentos_contabeis": True,
                             "ecac": True, "open_finance": True},
            "receita_bruta": 90000, "margem_liquida": 18,
            "score_geral": 82,
            "open_finance": {"saldo_consolidado": 30000,
                             "cet_medio_am": 1.2},
            "ecac": {"total_debitos_abertos": 0, "status_cnd": "REGULAR"},
            "nivel_confianca": {"nivel": "OURO"},
        }


rc.get_db = lambda: ConnFake()
rc.DiagnosticoEngine = EngineFake

app = Flask(__name__)
app.secret_key = secrets.token_urlsafe(16)
app.register_blueprint(rc.consultoria_bp)


def admin_fake(fn):
    @wraps(fn)
    def wrapper(*a, **k):
        role = request.headers.get("X-Test-Role", "SUPERADMIN")
        if role == "SEM-LOGIN":
            return jsonify({"erro": "Nao autenticado"}), 401
        if role not in ("ADMIN", "SUPERADMIN", "CONSULTOR"):
            return jsonify({"erro": "Acesso restrito"}), 403
        empresa = request.headers.get("X-Test-Empresa", "")
        request.usuario_ctx = {
            "role": role, "email": "adm@exemplo.com",
            "empresa_id": empresa or None, "usuario_id": "1"}
        return fn(*a, **k)
    return wrapper


app.config["ADMIN_REQUIRED_API"] = admin_fake
app.config["LOGIN_REQUIRED_API"] = admin_fake
http = app.test_client()
MASTER = {"X-Test-Role": "SUPERADMIN"}
ADMIN_LCA = {"X-Test-Role": "ADMIN", "X-Test-Empresa": "emp-lca"}
CLIENTE = {"X-Test-Role": "CLIENTE"}
SEM_LOGIN = {"X-Test-Role": "SEM-LOGIN"}

# --- carteira: empresas aparecem mesmo com uma falhando + PF junto ---
r = http.get("/api/admin/carteira-360", headers=MASTER)
d = r.get_json() or {}
empresas = d.get("empresas") or []
pessoas = d.get("pessoas_fisicas") or []
nomes_emp = [e["nome"] for e in empresas]
nomes_pf = [p["nome"] for p in pessoas]
check("carteira 200 com empresas e PF",
      r.status_code == 200 and len(empresas) == 5 and len(pessoas) == 3,
      f"{r.status_code} {nomes_emp} {nomes_pf}")
check("Assados e Empresa Teste aparecem",
      "Casa de Assados" in nomes_emp
      and "Empresa Teste Ltda" in nomes_emp)
check("Leandro, Maria e PF sem conta aparecem como PF",
      nomes_pf == ["Leandro Canuto", "Maria Silva", "Pessoa Sem Conta"]
      and all(p["tipo"] == "PESSOA_FISICA" for p in pessoas))
check("PJ nao entra como PF", "Nao Entra Como PF" not in nomes_pf)
check("contadores separados empresas/PF",
      d.get("total_empresas") == 5
      and d.get("total_pessoas_fisicas") == 3
      and d.get("exibidas") == 5
      and d.get("exibidas_pessoas_fisicas") == 3)
check("lista padrao leve nao roda diagnostico pesado",
      EngineFake.chamadas == 0
      and d.get("diagnostico_modo") == "leve"
      and d.get("diagnosticos_pendentes") == 5
      and all(e["score_360"] is None and e["diagnostico_pendente"]
              for e in empresas))
r = http.get("/api/admin/carteira-360?diagnostico=detalhado",
             headers=MASTER)
d = r.get_json() or {}
empresas = d.get("empresas") or []
check("diagnostico detalhado sob pedido roda o motor",
      r.status_code == 200 and EngineFake.chamadas == 5
      and d.get("diagnostico_modo") == "detalhado")
falha = next(e for e in empresas if e["id"] == "emp-falha")
check("empresa que falha aparece sem dados, nao derruba as outras",
      falha["score_360"] is None and falha["faturamento_mensal"] is None
      and "indisponível" in (falha["erro_diagnostico"] or "")
      and d.get("falhas_diagnostico") == 1)
teste = next(e for e in empresas if e["id"] == "emp-teste")
check("demonstracao nao vira faturamento/score/saldo real",
      teste["faturamento_mensal"] is None and teste["score_360"] is None
      and teste["saldo_caixa"] is None
      and teste["potencial_receita_edras"] is None
      and "Sem dados suficientes" in (teste["erro_diagnostico"] or ""))
assados = next(e for e in empresas if e["id"] == "emp-assados")
check("empresa com fonte real mantem valores reais",
      assados["faturamento_mensal"] == 90000
      and assados["score_360"] == 82 and assados["saldo_caixa"] == 30000)
corpo = r.get_data(as_text=True)
check("documento completo nunca na carteira (mascarado)",
      DOC_PF not in corpo and DOC_PJ not in corpo
      and "***.***.***-09" in corpo)
pf_sem = next(p for p in pessoas if p["id"] == "9")
check("PF sem conta/sem empresa no radar, sem valor inventado",
      pf_sem["sem_conta"] is True and pf_sem["empresa_id"] is None
      and pf_sem["faturamento_mensal"] is None
      and pf_sem["score_360"] is None)

# empresa lenta no detalhado: orcamento corta o resto, lista volta
EngineFake.chamadas = 0
EngineFake.atraso = 0.05
orcamento_ok = rc.CARTEIRA_DIAGNOSTICO_ORCAMENTO_SEGUNDOS
rc.CARTEIRA_DIAGNOSTICO_ORCAMENTO_SEGUNDOS = 0.01
try:
    inicio = time.monotonic()
    r = http.get("/api/admin/carteira-360?diagnostico=detalhado",
                 headers=MASTER)
    duracao = time.monotonic() - inicio
finally:
    rc.CARTEIRA_DIAGNOSTICO_ORCAMENTO_SEGUNDOS = orcamento_ok
    EngineFake.atraso = 0
d = r.get_json() or {}
check("empresa lenta nao trava a lista: orcamento deixa resto pendente",
      r.status_code == 200 and len(d.get("empresas") or []) == 5
      and EngineFake.chamadas < 5
      and (d.get("diagnosticos_pendentes") or 0) >= 3
      and duracao < 1,
      f"chamadas={EngineFake.chamadas} duracao={duracao:.2f}")
EngineFake.chamadas = 0

# escopo: ADMIN comum so PF do escopo dele; master todas
r = http.get("/api/admin/carteira-360", headers=ADMIN_LCA)
d = r.get_json() or {}
check("ADMIN comum ve so PF do escopo (sem vazar Maria)",
      [p["nome"] for p in d.get("pessoas_fisicas", [])]
      == ["Leandro Canuto"]
      and d.get("total_pessoas_fisicas") == 1)

# vazio honesto
VAZIO["ativo"] = True
r = http.get("/api/admin/carteira-360", headers=MASTER)
d = r.get_json() or {}
check("carteira vazia: 200, listas vazias, totais 0",
      r.status_code == 200 and d.get("empresas") == []
      and d.get("pessoas_fisicas") == []
      and d.get("total_empresas") == 0
      and d.get("total_pessoas_fisicas") == 0)
VAZIO["ativo"] = False

# --- inspecao de UMA empresa/PF ---
r = http.get("/api/admin/empresa-360/emp-assados", headers=MASTER)
d = r.get_json() or {}
check("empresa-360 busca so a clicada",
      r.status_code == 200
      and (d.get("empresa") or {}).get("nome") == "Casa de Assados")
r = http.get("/api/admin/empresa-360/emp-falha", headers=MASTER)
d = r.get_json() or {}
check("empresa-360 que falha: linha honesta, nao 500",
      r.status_code == 200
      and (d.get("empresa") or {}).get("score_360") is None
      and "indisponível" in ((d.get("empresa") or {})
                             .get("erro_diagnostico") or ""))
check("empresa-360 inexistente 404",
      http.get("/api/admin/empresa-360/nao-existe",
               headers=MASTER).status_code == 404)
check("empresa-360 id invalido 400",
      http.get("/api/admin/empresa-360/..%3BDROP",
               headers=MASTER).status_code in (400, 404))

r = http.get("/api/admin/pessoa-fisica-360/7", headers=MASTER)
d = r.get_json() or {}
pessoa = d.get("pessoa_fisica") or {}
check("PF-360 valida com dados reais e documento mascarado",
      r.status_code == 200 and pessoa.get("nome") == "Leandro Canuto"
      and pessoa.get("documento_mascarado") == "***.***.***-09"
      and DOC_PF not in r.get_data(as_text=True)
      and pessoa.get("renda_mensal") == 9000)
r = http.get("/api/admin/pessoa-fisica-360/9", headers=MASTER)
pessoa = (r.get_json() or {}).get("pessoa_fisica") or {}
check("PF-360 sem conta abre sem criar empresa/conta",
      r.status_code == 200 and pessoa.get("sem_conta") is True
      and pessoa.get("empresa_id") is None)
check("PF-360 inexistente 404",
      http.get("/api/admin/pessoa-fisica-360/999",
               headers=MASTER).status_code == 404)
check("PF-360 id invalido nao abre pessoa errada",
      http.get("/api/admin/pessoa-fisica-360/abc",
               headers=MASTER).status_code == 404)
check("PF de outro escopo nao vaza para ADMIN comum (404)",
      http.get("/api/admin/pessoa-fisica-360/6",
               headers=ADMIN_LCA).status_code == 404)
check("PF do escopo abre para ADMIN comum",
      http.get("/api/admin/pessoa-fisica-360/7",
               headers=ADMIN_LCA).status_code == 200)

for caminho in ("/api/admin/carteira-360",
                "/api/admin/empresa-360/emp-assados",
                "/api/admin/pessoa-fisica-360/7"):
    check(f"sem login 401: {caminho}",
          http.get(caminho, headers=SEM_LOGIN).status_code == 401)
    check(f"cliente/parceiro 403: {caminho}",
          http.get(caminho, headers=CLIENTE).status_code == 403)

# banco lento/morto: 503 claro, sem excecao crua
get_db_ok = rc.get_db


def get_db_morto():
    raise RuntimeError("conexao morta ficticia com detalhe interno")


rc.get_db = get_db_morto
for caminho in ("/api/admin/carteira-360",
                "/api/admin/empresa-360/emp-assados",
                "/api/admin/pessoa-fisica-360/7"):
    r = http.get(caminho, headers=MASTER)
    check(f"banco fora: 503 claro em {caminho}",
          r.status_code == 503
          and "detalhe interno" not in r.get_data(as_text=True)
          and bool((r.get_json() or {}).get("erro")))
rc.get_db = get_db_ok

# timeouts de conexao/statement no codigo das rotas e do app
consultoria = ler("routes/routes_consultoria.py")
app_py = ler("app.py")
check("get_db consultoria com connect/statement timeout",
      "connect_timeout=5" in consultoria
      and "statement_timeout=10000" in consultoria)
check("get_db app com connect timeout (sem teto global de consulta)",
      "connect_timeout=5" in app_py)

# --- front: radar, mesma aba, timeout/erro, cache ---
admin = ler("static/admin.html")
index = ler("static/index.html")
sw = ler("static/sw.js")
pwa = ler("static/pwa.js")
check("radar timeout preserva lista boa/KPI e tem tentar de novo",
      "tinhaListaBoa" in admin
      and "A última lista carregada continua na tela" in admin
      and "nenhum KPI foi zerado" in admin
      and ">Tentar de novo</button>" in admin
      and "window.__carteiraTotalEmpresas = 0" not in admin
      and "apiFetchComTimeout('/api/admin/carteira-360', {}, 15000)" in admin
      and "empresasDiagnosticadas" in admin)
check("radar busca autenticado com timeout e no-store",
      "apiFetchComTimeout('/api/admin/carteira-360', {}, 15000)" in admin
      and "cache: 'no-store'" in admin
      and "AbortController" in admin)
check("radar separa empresas/PF e tem filtro PF",
      'id="total-pessoas-fisicas"' in admin
      and 'value="PESSOAS_FISICAS"' in admin
      and "pessoas_fisicas" in admin)
check("radar PF com documento mascarado e Abrir 360 so com id",
      "documento_mascarado" in admin
      and "/entrar?inspecionar_cliente_id=${encodeURIComponent(id)}"
      in admin)
check("radar erro de carga != lista vazia",
      "Carteira não carregada" in admin
      and "carteiraErroCarga" in admin
      and "resposta vazia ou inválida da carteira" in admin)
check("inspecao nao busca carteira inteira",
      "/api/admin/carteira-360" not in index
      and "/api/admin/empresa-360/" in index
      and "/api/admin/pessoa-fisica-360/" in index)
secao = index[index.index("// 6. INSPECAO DO ADM"):]
# A janela nova da impressao ABNT da APIE e outra funcao; a trava
# vale para abrir a inspecao/360, que fica na mesma aba.
inspecao = secao[:secao.index("function imprimirApieAbnt")] \
    if "function imprimirApieAbnt" in secao else secao
check("inspecao mesma aba, sem pop-up/janela nova",
      "window.open" not in inspecao
      and 'target="_blank"' not in inspecao
      and "/static/admin.html" in secao)
check("carregando sempre resolve: timeout, tentar de novo, voltar",
      "AbortController" in secao and "15000" in secao
      and "Tentar de novo" in secao
      and "Voltar ao Console ADM" in secao
      and "timeout" in secao and "Falha de rede" in secao
      and "Resposta vazia ou inválida" in secao)
check("PF titulo com nome da pessoa e fichario de empresa escondido",
      "atualizarTituloEmpresaAtual(\n        nome, 'Pessoa Física'"
      in index and "esconderFichariosInspecao" in index)
check("cache: SW v4 rede-primeiro, API fora, offline mantido",
      "edras360-v4" in sw and "cache: 'no-store'" in sw
      and "url.pathname.indexOf('/api/') === 0" in sw
      and "/offline.html" in sw)
check("cache: PWA atualiza SW sem cache HTTP",
      "updateViaCache: 'none'" in pwa)
check("radar KPI cadastradas x conectadas a ponte, inicial carregando",
      "Empresas (cadastradas + espelhadas):" in admin
      and "Conectadas à ponte LcA-ERP:" in admin
      and 'id="total-empresas">—<' in admin
      and "Carregando empresas e pessoas físicas" in admin)
check("topo do console mostra sessao ADM, nao Entrar (login)",
      'id="sessao-topo-adm"' in admin
      and "atualizarTopoSessaoAdm" in admin
      and "sairConsoleAdm" in admin)
check("parceiros front com timeout e erro claro",
      "apiFetchComTimeout('/api/parceiros', {}, 15000)" in admin
      and "Resposta vazia ou inválida dos parceiros" in admin)
parceiros_py = ler("routes/routes_parceiros.py")
check("parceiros GET sem DDL, erro 503 com codigo",
      "GET somente leitura: NENHUM DDL" in parceiros_py
      and "parceiros-indisponivel" in parceiros_py
      and 'return jsonify({"erro": str(e)}), 500' not in parceiros_py)
check("cache: app HTML/API no-store, JS/CSS no-cache",
      'response.headers["Cache-Control"] = "no-store"' in app_py
      and 'response.headers["Cache-Control"] = "no-cache"' in app_py)

# parceiros GET: DDL proibido na leitura, tabela ausente = vazio honesto
try:
    from routes import routes_parceiros as rpar

    class CurParceirosFake:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, sql, params=None):
            s_sql = " ".join(sql.split())
            if s_sql.startswith(("CREATE TABLE", "ALTER TABLE")):
                raise AssertionError("DDL na leitura de parceiros")
            if "to_regclass" in s_sql:
                self._rows = [{"reg": None, "exists": False}]
            elif "information_schema.columns" in s_sql:
                self._rows = []
            else:
                self._rows = []

        def fetchone(self):
            return self._rows[0] if self._rows else None

        def fetchall(self):
            return list(self._rows)

    class ConnParceirosFake:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def cursor(self):
            return CurParceirosFake()

        def commit(self):
            pass

        def rollback(self):
            pass

    rpar.get_db = lambda: ConnParceirosFake()
    app_parc = Flask(__name__)
    app_parc.secret_key = secrets.token_urlsafe(16)
    app_parc.register_blueprint(rpar.parceiros_bp)
    app_parc.config["LOGIN_REQUIRED_API"] = admin_fake
    app_parc.config["ADMIN_REQUIRED_API"] = admin_fake
    r = app_parc.test_client().get("/api/parceiros", headers=MASTER)
    d = r.get_json() or {}
    check("parceiros GET sem tabelas: 200 vazio honesto, sem DDL",
          r.status_code == 200 and d.get("parceiros") == []
          and d.get("clientes") == [], f"{r.status_code} {d}")
    rpar.get_db = get_db_morto
    r = app_parc.test_client().get("/api/parceiros", headers=MASTER)
    d = r.get_json() or {}
    check("parceiros banco fora: 503 com codigo, sem detalhe interno",
          r.status_code == 503
          and d.get("erro_codigo") == "parceiros-indisponivel"
          and "detalhe interno" not in r.get_data(as_text=True))
except Exception as e:
    check("parceiros GET somente leitura", False, str(e)[:200])

# headers reais do app (sem banco: telas estaticas e API recusada)
try:
    import app as modulo_app
    cliente_app = modulo_app.app.test_client()
    for caminho, esperado in (
            ("/entrar", "no-store"),
            ("/static/admin.html", "no-store"),
            ("/static/i18n.js", "no-cache"),
            ("/sw.js", "no-store"),
            ("/api/admin/carteira-360", "no-store")):
        r = cliente_app.get(caminho)
        check(f"header cache {caminho} = {esperado}",
              r.headers.get("Cache-Control") == esperado,
              f"{r.status_code} {r.headers.get('Cache-Control')}")
except Exception as e:  # pragma: no cover
    check("headers reais do app", False, str(e)[:200])

# --- comportamento JS da inspecao (node, funcoes reais) ---
def extrair(html, nome):
    ini = html.index(f"function {nome}(")
    ini = html.rfind("\n", 0, ini) + 1
    profundidade = 0
    for i in range(html.index("{", ini), len(html)):
        if html[i] == "{":
            profundidade += 1
        elif html[i] == "}":
            profundidade -= 1
            if profundidade == 0:
                return html[ini:i + 1]
    raise AssertionError(nome)


harness = r"""
const falhas = [];
function checa(cond, msg) { console.log((cond ? 'ok  ' : 'FALHA ') + msg); if (!cond) falhas.push(msg); }
const elementos = {};
function el(id) {
  if (!elementos[id]) elementos[id] = { style: {}, innerHTML: '', innerText: '', textContent: '', value: '' };
  return elementos[id];
}
const paineis = [{ style: {} }, { style: {} }];
global.document = { getElementById: el, title: '', querySelectorAll: () => paineis };
global.window = { location: { search: '' } };
global.localStorage = { getItem: () => 'token-teste' };
let inspecionandoEmpresaComoAdmin = false;
let clienteAtualInfo = {}, nivelConfiancaAtual = null, numeroContaAtual = '';
let lgpdEmpresaInspecionadaId = null;
let inspecaoSolicitadaChave = null, inspecaoCargaSeq = 0, scoreBaseApi = null;
let dados360ReaisCarregados = false, estadoNeutro360 = '';
function neutralizar360Real(mensagem){ dados360ReaisCarregados = false; scoreBaseApi = null; estadoNeutro360 = mensagem || ''; }
let tituloChamado = null, fetchChamado = 0, ultimaUrl = '', modoFetch = 'ok';
function escParc(v){ return String(v==null?'':v).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }
function seloNivel(n){ return '[' + n + ']'; }
function atualizarTituloEmpresaAtual(nome, rotulo, subtitulo){ tituloChamado = { nome, rotulo, subtitulo }; }
function limparTituloEmpresaAtual(){ tituloChamado = null; el('card-pessoa-fisica-360').style.display = 'none'; }
function formatarCadastroEmpresa(v){ return v || '—'; }
function mostrarCadastroEmpresa(v){}
function carregarStatusLgpd(){}
function abrirFichario(n){ paineis.forEach(p => p.style.display = 'block'); }
function recalcularEstrategiaEdras(o){}
let relatorioConfiabilidadeChamado = null;
function carregarRelatorioConfiabilidade(empresaId, clienteId){ relatorioConfiabilidadeChamado = { empresaId, clienteId }; }
global.fetch = async function(url, opts) {
  fetchChamado++; ultimaUrl = url;
  if (opts && opts.cache !== 'no-store') throw new Error('sem no-store');
  if (modoFetch === 'timeout') { const e = new Error('abort'); e.name = 'AbortError'; throw e; }
  if (modoFetch === 'rede') throw new TypeError('network down');
  if (modoFetch === 'vazio') return { ok: true, status: 200, json: async () => ({}) };
  if (modoFetch === '403') return { ok: false, status: 403, json: async () => ({}) };
  if (url.includes('pessoa-fisica-360')) return { ok: true, status: 200, json: async () => ({ pessoa_fisica: {
    id: '9', nome: 'Pessoa Sem Conta', documento_mascarado: '***.***.***-09',
    sem_conta: true, empresa_id: null, status: 'NOVO', totais: {},
    erro_diagnostico: 'Sem dados suficientes para o diagnóstico — nenhum valor foi inventado.' } }) };
  return { ok: true, status: 200, json: async () => ({ empresa: {
    id: 'emp-teste', nome: 'Empresa Teste Ltda', documento_mascarado: '**.***.***/****-95',
    setor: 'X', status: 'ATIVO', dados_disponiveis: false, score_360: null,
    erro_diagnostico: 'Sem dados suficientes para o diagnóstico — nenhum valor foi inventado.' } }) };
};

__FUNCOES__

(async () => {
  // timeout: erro claro + tentar de novo + voltar, nada aberto
  modoFetch = 'timeout'; inspecaoSolicitadaChave = 'EMPRESA:emp-teste';
  await abrirInspecaoPorId('emp-teste');
  checa(el('aviso-inspecao').innerHTML.includes('timeout')
        && el('aviso-inspecao').innerHTML.includes('Tentar de novo')
        && el('aviso-inspecao').innerHTML.includes('/static/admin.html')
        && inspecaoSolicitadaChave === null
        && el('visao-cliente').style.display === 'none',
        'timeout termina em erro com tentar de novo/voltar');
  // falha de rede
  modoFetch = 'rede';
  await abrirInspecaoPessoaFisicaPorId('9');
  checa(el('aviso-inspecao').innerHTML.includes('Falha de rede')
        && el('aviso-inspecao').innerHTML.includes('Tentar de novo'),
        'erro de rede termina em erro claro');
  // resposta vazia
  modoFetch = 'vazio';
  await abrirInspecaoPorId('emp-teste');
  checa(el('aviso-inspecao').innerHTML.includes('Resposta vazia'),
        'resposta vazia nao abre nada nem fica carregando');
  // sem permissao
  modoFetch = '403';
  await abrirInspecaoPessoaFisicaPorId('9');
  checa(el('aviso-inspecao').innerHTML.includes('restrito ao administrador'),
        'sem permissao avisa e nao abre pessoa errada');
  // id invalido nem chama a rede
  fetchChamado = 0;
  await abrirInspecaoPessoaFisicaPorId('9;DROP');
  checa(fetchChamado === 0
        && el('aviso-inspecao').innerHTML.includes('não identificada'),
        'id PF invalido: sem rede, sem abrir');
  // PF valida sem empresa: titulo da pessoa, card PF, fichario escondido
  modoFetch = 'ok';
  await abrirInspecaoPessoaFisicaPorId('9');
  checa(ultimaUrl === '/api/admin/pessoa-fisica-360/9'
        && tituloChamado && tituloChamado.nome === 'Pessoa Sem Conta'
        && tituloChamado.rotulo === 'Pessoa Física'
        && el('card-pessoa-fisica-360').style.display === 'block'
        && el('conteudo-pessoa-fisica-360').innerHTML.includes('Sem dados suficientes')
        && el('fichario-bar').style.display === 'none'
        && paineis.every(p => p.style.display === 'none')
        && el('ficha-6').style.display === 'block'
        && relatorioConfiabilidadeChamado
        && relatorioConfiabilidadeChamado.clienteId === '9',
        'PF sem empresa abre 360 honesto com nome no titulo');
  // empresa sem dados: titulo dela, sem fichario demo
  await abrirInspecaoPorId('emp-teste');
  checa(ultimaUrl === '/api/admin/empresa-360/emp-teste'
        && tituloChamado && tituloChamado.nome === 'Empresa Teste Ltda'
        && el('fichario-bar').style.display === 'none'
        && el('conteudo-pessoa-fisica-360').innerHTML.includes('Sem dados suficientes')
        && el('ficha-6').style.display === 'block'
        && relatorioConfiabilidadeChamado.empresaId === 'emp-teste',
        'empresa sem dados nao mostra fichario de demonstracao');
  console.log('\n' + falhas.length + ' falha(s) JS');
  process.exit(falhas.length ? 1 : 0);
})();
"""
funcoes = "\n".join(
    ["const VOLTAR_CONSOLE_HTML = ' <a href=\"/static/admin.html\" "
     "style=\"font-weight:700;\">Voltar ao Console ADM</a>';"]
    + [extrair(index, n) for n in [
        "mostrarAvisoInspecao", "repetirInspecao", "mostrarErroInspecao",
        "buscarInspecao", "erroInspecaoDeStatus", "prepararTelaInspecao",
        "esconderFichariosInspecao", "mostrarFichariosInspecao",
        "mostrarSomenteRelatorioInspecao",
        "rotuloSetorAmigavel", "linhaResumoInspecao",
        "valorBRLouSemDados",
        "abrirInspecaoPorId", "abrirInspecaoPessoaFisicaPorId",
        "inspecionarPessoaFisicaComoAdmin",
        "inspecionarClienteComoAdmin"]])
codigo = harness.replace("__FUNCOES__", funcoes)
with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False,
                                 encoding="utf-8") as f:
    f.write(codigo)
    caminho = f.name
try:
    r = subprocess.run(["node", caminho], capture_output=True, text=True,
                       timeout=60)
    print(r.stdout, end="")
    if r.stderr:
        print(r.stderr)
    check("comportamento JS inspecao PF/empresa (node)",
          r.returncode == 0)
finally:
    os.unlink(caminho)

print(f"\n{len(FALHAS)} falha(s)")
sys.exit(1 if FALHAS else 0)

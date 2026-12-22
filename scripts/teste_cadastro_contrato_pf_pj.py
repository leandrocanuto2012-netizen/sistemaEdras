"""Cadastro site -> contrato -> conta: PF (CPF) e PJ (CNPJ), sem banco real.

Regressao 22/12/2026: pessoa fisica/empresa convencional nao finalizava
na assinatura. Cobre o caminho feliz PF/PJ, CNPJ/CPF/e-mail ja cadastrados
(assinatura grava e o motivo volta claro, nunca 500 de UNIQUE), lead
duplicado reenviado (atualiza sem apagar contrato; documento diferente
recusa) e as travas de tela (documento validado no passo 2 do site e
motivo da conta visivel no sucesso do contrato).

Rodar: python3 scripts/teste_cadastro_contrato_pf_pj.py
"""
import json
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FALHAS = []


def check(nome, condicao, detalhe=""):
    print(("OK   " if condicao else "FALHA ") + nome
          + (f" ({detalhe})" if detalhe and not condicao else ""))
    if not condicao:
        FALHAS.append(nome)


try:
    from flask import Flask
    from routes import routes_planejamento as rp
    from routes.routes_planejamento import planejamento_bp
except ImportError as e:
    print(f"(rotas puladas sem dependencias: {e})")
    sys.exit(0)

ESTADO = {"leads": [], "empresas": [], "usuarios": [], "assinaturas": [],
          "seq": 0}
COLS = {
    "empresas": {"id", "nome", "razao_social", "cnpj", "setor_codigo",
                 "porte"},
    "usuarios": {"id", "empresa_id", "nome", "email", "senha_hash",
                 "perfil", "role", "ativo"},
}


def digitos(v):
    return re.sub(r"\D", "", str(v or ""))


class CurFake:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        params = list(params or [])
        s = " ".join(sql.split())
        self.rows = []
        if "to_regclass" in s:
            self.rows = [{"reg": "x"}]
        elif "information_schema.columns" in s:
            if params and params[0] in COLS:
                self.rows = [{"column_name": c} for c in COLS[params[0]]]
            else:
                self.rows = [{"?column?": 1}]
        elif "pg_advisory_xact_lock" in s:
            pass
        elif s.startswith("ALTER TABLE public.empresas ADD COLUMN"):
            COLS["empresas"].add("documento_responsavel")
        elif s.startswith("ALTER TABLE"):
            pass
        elif s.startswith("SELECT id, whatsapp FROM public.leads_site"):
            self.rows = [{"id": l["id"], "whatsapp": l.get("whatsapp")}
                         for l in ESTADO["leads"]
                         if l["email"].lower() == params[0]
                         and l["status"] == "NOVO"]
        elif s.startswith("INSERT INTO public.leads_site"):
            ESTADO["seq"] += 1
            lead = {"id": ESTADO["seq"], "nome": params[0],
                    "email": params[1], "whatsapp": params[2],
                    "empresa": params[3], "segmento": params[4],
                    "status": "NOVO",
                    "dados_completos": json.loads(params[7])}
            ESTADO["leads"].append(lead)
            self.rows = [{"id": lead["id"]}]
        elif s.startswith("SELECT dados_completos") and "leads_site" in s:
            self.rows = [{"dados_completos": l.get("dados_completos"),
                          "status": l["status"]}
                         for l in ESTADO["leads"] if l["id"] == params[0]]
        elif s.startswith("SELECT * FROM public.leads_site"):
            self.rows = [dict(l) for l in ESTADO["leads"]
                         if l["id"] == params[0]]
        elif s.startswith("UPDATE public.leads_site SET nome"):
            # reenvio do cadastro completo no lead duplicado
            for l in ESTADO["leads"]:
                if l["id"] == params[-1]:
                    (l["nome"], l["whatsapp"], l["empresa"],
                     l["segmento"]) = params[0], params[1], params[2], params[3]
                    l["dados_completos"] = json.loads(params[6])
        elif s.startswith("UPDATE public.leads_site SET dados_completos"):
            for l in ESTADO["leads"]:
                if l["id"] == params[1]:
                    l["dados_completos"] = json.loads(params[0])
        elif s.startswith("SELECT id FROM public.usuarios"):
            self.rows = [{"id": u["id"]} for u in ESTADO["usuarios"]
                         if u["email"].strip().lower() == params[0]]
        elif s.startswith("SELECT id FROM public.empresas"):
            campo = ("documento_responsavel"
                     if "documento_responsavel" in s else "cnpj")
            self.rows = [{"id": e["id"]} for e in ESTADO["empresas"]
                         if digitos(e.get(campo)) == params[0]]
        elif s.startswith("INSERT INTO public."):
            tabela = s.split("public.")[1].split(" ")[0].split("(")[0]
            cols = [c.strip() for c in
                    s[s.index("(") + 1:s.index(")")].split(",")]
            novo = dict(zip(cols, params))
            # UNIQUE real de empresas.cnpj (models/models.py)
            if tabela == "empresas" and novo.get("cnpj") and any(
                    digitos(e.get("cnpj")) == digitos(novo["cnpj"])
                    for e in ESTADO["empresas"]):
                raise Exception("duplicate key value violates unique "
                                "constraint empresas_cnpj_key")
            ESTADO["seq"] += 1
            novo["id"] = str(ESTADO["seq"])
            ESTADO[tabela].append(novo)
            self.rows = [{"id": novo["id"],
                          "trial_ate": datetime.now(timezone.utc)}]
        else:
            raise AssertionError(f"SQL nao simulado: {s[:180]}")

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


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


rp.get_db = lambda: ConnFake()
app = Flask(__name__)
app.secret_key = "teste"
app.register_blueprint(planejamento_bp)
http = app.test_client()


def cadastrar(nome, email, doc, tipo, empresa, telefone="(41) 99999-0000"):
    return http.post("/api/public/lead-completo", json={
        "nome": nome, "email": email, "telefone": telefone,
        "empresa": empresa, "segmento": "Comércio",
        "faturamento_faixa": "ATE_30K", "lgpd": True,
        "cliente": {"tipo_pessoa": tipo, "nome": nome, "documento": doc,
                    "email": email, "telefone": telefone,
                    "empresa_trabalho": empresa}})


def assinar(lead_id, nome, email, doc):
    return http.post("/api/public/contrato-assinar", json={
        "lead_id": lead_id, "nome": nome, "documento": doc, "email": email,
        "tipo_assinatura": "digitada", "assinatura": nome,
        "aceite_lgpd": True, "senha_acesso": "senha-teste-123"})


# --- PF feliz: CPF assina, conta criada, CPF guardado na empresa ---
r = cadastrar("Pessoa Fisica Teste", "pf@exemplo.com", "111.444.777-35",
              "PF", "Empresa PF Teste")
check("PF cadastro completo = 201", r.status_code == 201, r.status_code)
lead_pf = (r.get_json() or {}).get("lead_id")
r = assinar(lead_pf, "Pessoa Fisica Teste", "pf@exemplo.com",
            "111.444.777-35")
corpo = r.get_json() or {}
check("PF contrato = 201 conta criada",
      r.status_code == 201 and corpo.get("conta_criada") is True
      and bool(corpo.get("protocolo")), f"{r.status_code} {corpo}")
check("PF empresa guarda documento_responsavel (CPF)",
      any(digitos(e.get("documento_responsavel")) == "11144477735"
          for e in ESTADO["empresas"]))

# --- PJ feliz: CNPJ assina, conta criada ---
r = cadastrar("Empresa Convencional Teste", "pj@exemplo.com",
              "11.222.333/0001-81", "PJ", "Empresa Convencional Teste",
              telefone="(41) 98888-0000")
check("PJ cadastro completo = 201", r.status_code == 201, r.status_code)
lead_pj = (r.get_json() or {}).get("lead_id")
r = assinar(lead_pj, "Empresa Convencional Teste", "pj@exemplo.com",
            "11.222.333/0001-81")
corpo = r.get_json() or {}
check("PJ contrato = 201 conta criada",
      r.status_code == 201 and corpo.get("conta_criada") is True
      and bool(corpo.get("protocolo")), f"{r.status_code} {corpo}")

# --- CNPJ ja cadastrado, e-mail novo: assina, motivo claro, sem 500 ---
r = cadastrar("Outra Empresa Teste", "pj2@exemplo.com",
              "11.222.333/0001-81", "PJ", "Outra Empresa Teste",
              telefone="(41) 97777-0000")
lead_dup = (r.get_json() or {}).get("lead_id")
r = assinar(lead_dup, "Outra Empresa Teste", "pj2@exemplo.com",
            "11.222.333/0001-81")
corpo = r.get_json() or {}
lead_gravado = [l for l in ESTADO["leads"] if l["id"] == lead_dup][0]
check("CNPJ duplicado: contrato grava (201) sem 500",
      r.status_code == 201 and bool(corpo.get("protocolo"))
      and bool((lead_gravado["dados_completos"] or {})
               .get("contrato_adesao")),
      f"{r.status_code} {corpo}")
check("CNPJ duplicado: conta nao duplica e motivo nomeia CNPJ",
      corpo.get("conta_criada") is False
      and "CNPJ" in (corpo.get("conta_motivo") or "")
      and len([e for e in ESTADO["empresas"]
               if digitos(e.get("cnpj")) == "11222333000181"]) == 1,
      str(corpo))

# --- CPF ja cadastrado, e-mail novo: idem ---
r = cadastrar("Pessoa Fisica Dois", "pf2@exemplo.com", "111.444.777-35",
              "PF", "Empresa PF Dois", telefone="(41) 96666-0000")
lead_dup_pf = (r.get_json() or {}).get("lead_id")
r = assinar(lead_dup_pf, "Pessoa Fisica Dois", "pf2@exemplo.com",
            "111.444.777-35")
corpo = r.get_json() or {}
check("CPF duplicado: contrato grava, conta nao duplica, motivo nomeia CPF",
      r.status_code == 201 and corpo.get("conta_criada") is False
      and "CPF" in (corpo.get("conta_motivo") or ""),
      f"{r.status_code} {corpo}")

# --- e-mail ja cadastrado: assina e motivo volta (tela mostra) ---
r = cadastrar("Pessoa Fisica Teste", "pf@exemplo.com", "529.982.247-25",
              "PF", "Empresa PF Teste", telefone="(41) 95555-0000")
lead_email = (r.get_json() or {}).get("lead_id")
r = assinar(lead_email, "Pessoa Fisica Teste", "pf@exemplo.com",
            "529.982.247-25")
corpo = r.get_json() or {}
check("e-mail duplicado: contrato grava, motivo + login_url",
      r.status_code == 201 and corpo.get("conta_criada") is False
      and bool(corpo.get("conta_motivo"))
      and corpo.get("login_url") == "/entrar",
      f"{r.status_code} {corpo}")

# --- lead duplicado reenviado: atualiza dados, preserva contrato ---
antes = [l for l in ESTADO["leads"] if l["id"] == lead_pf][0]
protocolo_antes = antes["dados_completos"]["contrato_adesao"]["protocolo"]
r = cadastrar("Pessoa Fisica Teste Atualizada", "pf@exemplo.com",
              "111.444.777-35", "PF", "Empresa PF Nova")
corpo = r.get_json() or {}
depois = [l for l in ESTADO["leads"] if l["id"] == lead_pf][0]
check("reenvio mesmo e-mail+telefone+documento atualiza o lead",
      r.status_code == 200 and corpo.get("duplicado") is True
      and depois["empresa"] == "Empresa PF Nova"
      and depois["dados_completos"]["cliente"]["nome"]
      == "Pessoa Fisica Teste Atualizada",
      f"{r.status_code} {corpo}")
check("reenvio preserva contrato ja assinado",
      depois["dados_completos"]["contrato_adesao"]["protocolo"]
      == protocolo_antes)

# --- lead duplicado com documento diferente: recusa clara, nada muda ---
r = cadastrar("Pessoa Fisica Teste", "pf@exemplo.com", "529.982.247-25",
              "PF", "Empresa Trocada")
corpo = r.get_json() or {}
depois = [l for l in ESTADO["leads"] if l["id"] == lead_pf][0]
check("reenvio com documento diferente = 409 sem sobrescrever",
      r.status_code == 409 and depois["empresa"] == "Empresa PF Nova"
      and digitos(depois["dados_completos"]["cliente"]["documento"])
      == "11144477735",
      f"{r.status_code} {corpo}")

# --- travas de tela ---
raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
site = open(os.path.join(raiz, "static", "site.html"),
            encoding="utf-8").read()
contrato_html = open(os.path.join(raiz, "static", "contrato-adesao.html"),
                     encoding="utf-8").read()
check("site valida CPF/CNPJ no passo 2 antes de avancar/enviar",
      "validarPasso(2)" in site or "documentoValido" in site)
check("contrato mostra conta_motivo no sucesso",
      "conta_motivo" in contrato_html and "conta-motivo" in contrato_html)
check("contrato valida digito do documento antes de enviar",
      "documentoValido" in contrato_html)

print(f"\n{len(FALHAS)} falha(s)")
sys.exit(1 if FALHAS else 0)

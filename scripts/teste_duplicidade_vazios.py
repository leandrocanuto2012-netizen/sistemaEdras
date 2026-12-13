"""Matriz duplicidade/vazios/tipo errado (2026-12-13), sem banco real.

Cobre os defeitos reproduzidos em produção: telefone +55 duplicando
lead, telefone inválido aceito, CNPJ inválido/duplicado no registro,
assinatura de contrato inválida gerando protocolo e rota logada com
tipo errado virando 500.

Rodar: python3 scripts/teste_duplicidade_vazios.py
"""
import base64
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.validacao import (  # noqa: E402
    ErroValidacao,
    cnpj_valido,
    imagem_base64_valida,
    normalizar_telefone,
    telefone_valido,
)

FALHAS = []


def check(nome, condicao, detalhe=""):
    print(("OK   " if condicao else "FALHA ") + nome
          + (f" ({detalhe})" if detalhe and not condicao else ""))
    if not condicao:
        FALHAS.append(nome)


# --- telefone / +55 ---
check("+55 normaliza igual ao nacional",
      normalizar_telefone("+55 41 99999-0000")
      == normalizar_telefone("(41) 99999-0000") == "41999990000")
check("celular válido", telefone_valido("(41) 99999-0000"))
check("fixo válido", telefone_valido("(41) 3222-1234"))
check("'abc' recusado", not telefone_valido("abc"))
check("'123' recusado", not telefone_valido("123"))
check("repetido recusado", not telefone_valido("(41) 99999-9999"))
check("tipo errado recusado", not telefone_valido(41999990000))

# --- CNPJ ---
check("CNPJ válido", cnpj_valido("11.222.333/0001-81"))
check("CNPJ dígito errado recusado", not cnpj_valido("11.222.333/0001-82"))

# --- imagem de assinatura ---
png = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64).decode()
check("PNG base64 válido", imagem_base64_valida(png))
check("PNG data URI válido",
      imagem_base64_valida(f"data:image/png;base64,{png}"))
check("base64 inválido recusado", not imagem_base64_valida("!!!nao-e-base64!!!"))
check("texto qualquer recusado",
      not imagem_base64_valida(base64.b64encode(b"assinatura falsa aqui!!").decode()))
check("SVG recusado",
      not imagem_base64_valida(
          "data:image/svg+xml;base64,"
          + base64.b64encode(b"<svg onload=alert(1)></svg>").decode()))

# --- rotas (validação antes do banco) ---
try:
    from flask import Flask
    from routes import routes_planejamento as rp
    from routes import routes_saas as rs
    from routes.routes_planejamento import planejamento_bp
    from routes.routes_saas import saas_bp
    from routes.routes_dois_fatores import dois_fatores_bp
except ImportError as e:  # sem Flask local: só a parte pura roda
    print(f"(rotas puladas sem dependências: {e})")
    print(f"\n{len(FALHAS)} falha(s)")
    sys.exit(1 if FALHAS else 0)

app = Flask(__name__)
app.secret_key = "teste"
app.register_blueprint(planejamento_bp)
app.register_blueprint(saas_bp)
app.register_blueprint(dois_fatores_bp)
cliente = app.test_client()

lead = {"nome": "Teste Matriz", "email": "matriz@exemplo.com",
        "lgpd_aceite": True}
r = cliente.post("/api/public/lead", json={**lead, "whatsapp": "abc"})
check("lead telefone 'abc' = 400 campo whatsapp",
      r.status_code == 400 and r.get_json().get("campo") == "whatsapp",
      r.status_code)
r = cliente.post("/api/public/lead", json={**lead, "whatsapp": "123"})
check("lead telefone '123' = 400", r.status_code == 400, r.status_code)
r = cliente.post("/api/public/lead",
                 json={**lead, "whatsapp": {"x": 1}})
check("lead whatsapp objeto = 400", r.status_code == 400, r.status_code)
r = cliente.post("/api/public/lead-completo",
                 json={"nome": "Teste Matriz", "email": "m@exemplo.com",
                       "telefone": "abc", "lgpd": True})
check("lead-completo telefone inválido = 400",
      r.status_code == 400, r.status_code)
r = cliente.post("/api/public/lead-completo",
                 json={"nome": "Teste Matriz", "email": "m@exemplo.com",
                       "lgpd": True,
                       "cliente": {"nome": "   ", "telefone": "123"}})
check("lead-completo cliente.telefone inválido = 400",
      r.status_code == 400, r.status_code)

# duplicidade +55: cursor fake com lead nacional já gravado
class CurFake:
    def execute(self, sql, params=None):
        self.sql = sql

    def fetchall(self):
        return [{"id": 7, "whatsapp": "(41) 99999-0000"}]


check("duplicado +55 reconhece o nacional",
      rp._lead_duplicado(CurFake(), "a@b.com", "+55 41 99999-0000") == 7)
check("telefone diferente não é duplicado",
      rp._lead_duplicado(CurFake(), "a@b.com", "(41) 98888-0000") is None)

# contrato: assinatura inválida não gera protocolo
contrato = {"nome": "Teste Matriz", "documento": "111.444.777-35",
            "email": "m@exemplo.com", "aceite_lgpd": True}
r = cliente.post("/api/public/contrato-assinar",
                 json={**contrato, "tipo_assinatura": "desenho",
                       "assinatura": "!!!invalido!!!"})
check("contrato desenho base64 inválido = 400 sem protocolo",
      r.status_code == 400 and "protocolo" not in (r.get_json() or {}),
      r.status_code)
r = cliente.post("/api/public/contrato-assinar",
                 json={**contrato, "tipo_assinatura": "upload",
                       "assinatura": base64.b64encode(
                           b"texto qualquer de upload").decode()})
check("contrato upload texto = 400 sem protocolo",
      r.status_code == 400 and "protocolo" not in (r.get_json() or {}),
      r.status_code)
r = cliente.post("/api/public/contrato-assinar",
                 json={**contrato, "tipo_assinatura": "digitada",
                       "assinatura": "1"})
check("contrato digitada curta = 400", r.status_code == 400, r.status_code)
r = cliente.post("/api/public/contrato-assinar",
                 json={**contrato, "tipo_assinatura": "desenho",
                       "assinatura": f"data:image/png;base64,{png}"})
check("contrato desenho PNG válido = 201 com protocolo",
      r.status_code == 201 and bool((r.get_json() or {}).get("protocolo")),
      r.status_code)

# registro: CNPJ inválido, nome/empresa de 1 caractere
registro = {"nome": "Teste Matriz", "empresa": "Empresa Matriz",
            "email": "reg@exemplo.com", "senha": "senha-forte-1",
            "plano": "ANTECIPADO"}
r = cliente.post("/api/saas/registro",
                 json={**registro, "cnpj": "11.222.333/0001-82"})
check("registro CNPJ inválido = 400 campo cnpj",
      r.status_code == 400 and r.get_json().get("campo") == "cnpj",
      r.status_code)
r = cliente.post("/api/saas/registro", json={**registro, "nome": "A"})
check("registro nome 1 caractere = 400", r.status_code == 400, r.status_code)
r = cliente.post("/api/saas/registro", json={**registro, "empresa": "B"})
check("registro empresa 1 caractere = 400",
      r.status_code == 400, r.status_code)
r = cliente.post("/api/saas/registro", json={**registro, "senha": {"x": 1}})
check("registro senha objeto = 400", r.status_code == 400, r.status_code)

# rota logada tipo errado = 400 (não 500)
with cliente.session_transaction() as sess:
    sess["usuario_id"] = "1"
    sess["empresa_id"] = "1"
    sess["email"] = "adm@exemplo.com"
    sess["role"] = "SUPERADMIN"
r = cliente.post("/api/saas/alterar-senha",
                 json={"senha_atual": {"x": 1}, "senha_nova": "nova-senha-1"})
check("alterar-senha tipo errado = 400", r.status_code == 400, r.status_code)
r = cliente.post("/api/saas/assinatura/criar",
                 json={"empresa_id": {"x": 1}, "plano": "EDRAS360"})
check("assinatura/criar empresa objeto = 400",
      r.status_code == 400, r.status_code)
r = cliente.post("/api/saas/assinatura/criar",
                 json={"empresa_id": "1", "plano": {"x": 1}})
check("assinatura/criar plano objeto = 400",
      r.status_code == 400, r.status_code)
r = cliente.post("/api/seguranca/iniciar", json={"senha": {"x": 1}})
check("2FA iniciar senha objeto = 400", r.status_code == 400, r.status_code)
r = cliente.post("/api/seguranca/exigencia",
                 json={"exigir": True, "prazo_dias": {"x": 1}})
check("2FA exigência prazo objeto = 400", r.status_code == 400, r.status_code)

# cliente logado (ADM): tipo errado = 400 antes do banco
def auth_fake(fn):
    from functools import wraps
    from flask import request

    @wraps(fn)
    def wrapper(*a, **k):
        request.usuario_ctx = {"role": "SUPERADMIN",
                               "email": "adm@exemplo.com",
                               "empresa_id": "1", "usuario_id": "1"}
        return fn(*a, **k)
    return wrapper


app.config["LOGIN_REQUIRED_API"] = auth_fake
r = cliente.post("/api/planejamento/clientes",
                 json={"nome": {"x": 1}})
check("criar cliente nome objeto = 400", r.status_code == 400, r.status_code)
r = cliente.post("/api/planejamento/clientes",
                 json={"nome": "Cliente Teste", "telefone": "abc"})
check("criar cliente telefone inválido = 400",
      r.status_code == 400, r.status_code)
r = cliente.post("/api/planejamento/clientes",
                 json={"nome": "Cliente Teste", "renda_mensal": {"x": 1}})
check("criar cliente renda objeto = 400", r.status_code == 400, r.status_code)
r = cliente.patch("/api/planejamento/leads/1", json={"status": {"x": 1}})
check("lead status objeto = 400", r.status_code == 400, r.status_code)

print(f"\n{len(FALHAS)} falha(s)")
sys.exit(1 if FALHAS else 0)

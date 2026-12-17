"""Teste de regressão do endurecimento de segurança (2026-12-16).

Roda sem banco (DATABASE_URL vazio de propósito) a partir da raiz do
repo:  python scripts/teste_seguranca_hardening.py
Cobre: SECRET_KEY obrigatória sem fallback, cabeçalhos de segurança,
erro 500 sem detalhe interno, papel padrão CLIENTE, rate limit do
login e chave de integração obrigatória na consulta de parceiro.
"""
import os
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)

# 1) Sem SECRET_KEY o app NÃO sobe (falha fechado, mensagem clara).
env = dict(os.environ)
env.pop("SECRET_KEY", None)
env["DATABASE_URL"] = ""
r = subprocess.run(
    [sys.executable, "-c", "import app"],
    cwd=RAIZ, env=env, capture_output=True, text=True)
assert r.returncode != 0, "app subiu sem SECRET_KEY!"
assert "SECRET_KEY" in (r.stderr + r.stdout), r.stderr[-500:]
print("ok 1 SECRET_KEY obrigatória, sem fallback")

os.environ["SECRET_KEY"] = "chave-de-teste-longa-o-suficiente-0123456789"
os.environ["DATABASE_URL"] = ""
os.environ.pop("EDRAS_PARCEIRO_API_KEYS", None)

import app as modulo_app  # noqa: E402
from flask import jsonify  # noqa: E402

app = modulo_app.app


@app.route("/api/_teste_500")
def _teste_500():
    return jsonify({"erro": "detalhe interno: SELECT * FROM segredos"}), 500


cliente = app.test_client()

# 2) Cabeçalhos de segurança presentes.
resp = cliente.get("/health")
assert resp.status_code == 200
for cabecalho in ("Content-Security-Policy",
                  "X-Content-Type-Options", "Referrer-Policy",
                  "Permissions-Policy"):
    assert cabecalho in resp.headers, f"faltou {cabecalho}"
# Moldura: so a propria origem e o dashboard do ERP do Master
# (2026-12-17); X-Frame-Options SAMEORIGIN bloquearia o embutido.
assert "frame-ancestors 'self' https://assados.onrender.com" \
    in resp.headers["Content-Security-Policy"]
assert resp.headers.get("X-Frame-Options") != "SAMEORIGIN"
assert "object-src 'none'" in resp.headers["Content-Security-Policy"]
print("ok 2 cabeçalhos de segurança")

# 2b) Trava CSRF por origem: escrita de site estranho e recusada;
# origem do ERP (moldura do Master) e a propria passam da trava
# (a rota responde pelo login, nao pela origem).
resp = cliente.post("/api/lgpd/aceite", json={},
                    headers={"Origin": "https://site-estranho.example"})
assert resp.status_code == 403, resp.status_code
resp = cliente.post("/api/lgpd/aceite", json={},
                    headers={"Origin": "https://assados.onrender.com"})
assert resp.status_code != 403 or b"origem" not in resp.data, resp.status_code
print("ok 2b trava CSRF por origem")

# 3) Erro 500 sem detalhe interno ao usuário.
resp = cliente.get("/api/_teste_500")
assert resp.status_code == 500
corpo = resp.get_data(as_text=True)
assert "detalhe interno" not in corpo and "SELECT" not in corpo, corpo
assert "Erro interno" in corpo
print("ok 3 erro 500 genérico")

# 4) Sessão sem papel é CLIENTE, nunca ADMIN.
with app.test_request_context("/"):
    from flask import session
    session["usuario_id"] = "123"
    ctx = modulo_app.extrair_contexto_usuario()
    assert ctx["role"] == "CLIENTE", ctx
print("ok 4 papel padrão CLIENTE")

# 5) Rate limit do login: 5 falhas do mesmo IP+conta bloqueiam.
from services.login_seguranca import (  # noqa: E402
    login_registrar_falha, login_registrar_sucesso,
    login_segundos_bloqueio)
for _ in range(5):
    login_registrar_falha("203.0.113.9", "alguem@exemplo.com")
assert login_segundos_bloqueio("203.0.113.9", "alguem@exemplo.com") > 0
login_registrar_sucesso("203.0.113.9", "alguem@exemplo.com")
assert login_segundos_bloqueio("203.0.113.9", "alguem@exemplo.com") == 0
print("ok 5 rate limit do login")

# 6) Parceiro: sem chave configurada = 503; configurada, sem chave ou
#    com chave errada = 401; com chave certa mas sem banco/auditoria,
#    nenhum dado é entregue (503 genérico).
resp = cliente.get("/api/parceiro/cliente/qualquer-numero")
assert resp.status_code == 503, resp.status_code
os.environ["EDRAS_PARCEIRO_API_KEYS"] = "k" * 40
resp = cliente.get("/api/parceiro/cliente/qualquer-numero")
assert resp.status_code == 401, resp.status_code
resp = cliente.get("/api/parceiro/cliente/qualquer-numero",
                   headers={"X-API-Key": "errada"})
assert resp.status_code == 401, resp.status_code
resp = cliente.get("/api/parceiro/cliente/qualquer-numero",
                   headers={"X-API-Key": "k" * 40})
assert resp.status_code == 503, resp.status_code
assert "DATABASE_URL" not in resp.get_data(as_text=True)
print("ok 6 parceiro exige chave de integração")

print("TODOS OS TESTES DE SEGURANÇA PASSARAM")

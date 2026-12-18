"""Matriz texto gigante / margem impossivel (2026-12-18), sem banco real.

Defeitos reproduzidos com Postgres local: nome/empresa/e-mail acima da
coluna VARCHAR(160) eram truncados em 200/254 pelo validador e
estouravam o INSERT com 500 (lead, registro e cliente ADM); margem de
9999% vinda do ERP virava elogio e score premiado; versao do termo de
adesao com tipo errado era gravada como str(dict).

Rodar: python3 scripts/teste_texto_gigante.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FALHAS = []


def check(nome, condicao, detalhe=""):
    print(("OK   " if condicao else "FALHA ") + nome
          + (f" ({detalhe})" if detalhe and not condicao else ""))
    if not condicao:
        FALHAS.append(nome)


from services.validacao import ErroValidacao, email_valido, texto  # noqa: E402

# texto acima do limite: 400 nomeando o campo, nunca truncar
try:
    texto({"nome": "N" * 180}, "nome", max_len=160, rotulo="nome")
    check("texto 180 > 160 recusado", False, "aceitou/truncou")
except ErroValidacao as e:
    check("texto 180 > 160 recusado nomeando campo",
          e.campo == "nome" and "muito longo" in e.mensagem, e.mensagem)
check("texto no limite aceito",
      texto({"nome": "N" * 160}, "nome", max_len=160) == "N" * 160)
check("texto normal aparado", texto({"nome": "  Ana  "}, "nome") == "Ana")

# e-mail acima da coluna (160): recusado, nao 500 no INSERT
try:
    email_valido({"email": "a" * 180 + "@teste.local"})
    check("e-mail 200 chars recusado", False, "aceitou")
except ErroValidacao as e:
    check("e-mail 200 chars recusado nomeando campo", e.campo == "email")

# margem impossivel nao premia nem elogia
try:
    from routes.routes_ponte_erp import montar_diagnostico
except ImportError as e:
    print(f"(ponte pulada sem dependencias: {e})")
else:
    d = montar_diagnostico({
        "faturamento": {"mes_atual": 100, "mes_anterior": 100,
                        "total_90d": 100},
        "resultado": {"receitas_90d": 100, "despesas_90d": 0,
                      "resultado_90d": 100, "margem_pct": 9999},
        "contas": {"a_receber_aberto": 0, "a_pagar_aberto": 0,
                   "vencidas_qtd": 0, "vencidas_valor": 0},
        "estoque": {"itens": 1, "valor_estoque": 10,
                    "abaixo_minimo_qtd": 0},
        "vendas": {"qtd_90d": 1, "ticket_medio": 100},
        "clientes": {"ativos_qtd": 1},
    })
    check("margem 9999 nao vira elogio",
          not any("9999" in a["texto"] for a in d["achados"]), d["achados"])
    d = montar_diagnostico({
        "faturamento": {"mes_atual": 1000, "mes_anterior": 1000,
                        "total_90d": 1000},
        "resultado": {"receitas_90d": 1000, "despesas_90d": 400,
                      "resultado_90d": 600, "margem_pct": 60},
        "contas": {"a_receber_aberto": 0, "a_pagar_aberto": 0,
                   "vencidas_qtd": 0, "vencidas_valor": 0},
        "estoque": {"itens": 1, "valor_estoque": 10,
                    "abaixo_minimo_qtd": 0},
        "vendas": {"qtd_90d": 1, "ticket_medio": 1000},
        "clientes": {"ativos_qtd": 1},
    })
    check("margem real 60 segue elogiada",
          any("Margem de 60" in a["texto"] for a in d["achados"]),
          d["achados"])

# termo de adesao: versao tipo errado 400 (sem banco: recusa antes)
os.environ.setdefault(
    "SECRET_KEY", "chave-de-teste-longa-o-suficiente-0123456789")
os.environ["DATABASE_URL"] = ""
try:
    import app as modulo_app
except ImportError as e:
    print(f"(app pulado sem dependencias: {e})")
else:
    cliente = modulo_app.app.test_client()
    with cliente.session_transaction() as sessao:
        sessao["usuario_id"] = "1"
        sessao["email"] = "teste@teste.local"
        sessao["empresa_id"] = "1"
        sessao["role"] = "ADMIN_CLIENTE"
    r = cliente.post("/api/termo-adesao/aceite", json={"versao": {"x": 1}})
    check("termo versao objeto 400", r.status_code == 400, r.status_code)
    r = cliente.post("/api/termo-adesao/aceite", json={"versao": 123})
    check("termo versao numero 400", r.status_code == 400, r.status_code)
    r = cliente.post("/api/termo-adesao/aceite", json={})
    check("termo sem versao 400", r.status_code == 400, r.status_code)

print(f"\n{len(FALHAS)} falha(s)")
sys.exit(1 if FALHAS else 0)

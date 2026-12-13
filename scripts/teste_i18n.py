"""Teste dos idiomas PT/EN/ES: toda tela servida carrega o i18n.js,
o dicionário tem entradas completas e o badge de plano traduz."""
import os, re, sys

RAIZ = os.path.join(os.path.dirname(__file__), "..")
falhas = []

def checa(cond, msg):
    print(("ok  " if cond else "FALHA ") + msg)
    if not cond:
        falhas.append(msg)

telas = ["site.html", "index.html", "portal.html", "admin.html",
         "contrato-adesao.html", "notificacoes.html",
         "cadastro-cliente.html", "sucessao-patrimonial.html",
         "planejamento-fiscal.html", "termo-adesao.html"]
for t in telas:
    html = open(os.path.join(RAIZ, "static", t), encoding="utf-8").read()
    checa("/static/i18n.js" in html, f"{t} carrega i18n.js")

js = open(os.path.join(RAIZ, "static", "i18n.js"), encoding="utf-8").read()
entradas = re.findall(r'^\s*\["', js, re.M)
checa(len(entradas) > 400, f"dicionário com {len(entradas)} entradas")
for trecho in ["LcA Dash AI — ecossistema ligado", "Sem plano",
               "Carteira de Empresas Clientes", "Gerar diagnóstico",
               "edras_idioma", "aguardando pagamento"]:
    checa(trecho in js, f"i18n cobre: {trecho}")
checa("el.remove()" in js, "aviso do contrato some ao voltar ao PT")

print("FALHAS:", len(falhas))
sys.exit(1 if falhas else 0)

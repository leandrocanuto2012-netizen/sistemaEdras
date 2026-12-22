"""Teste do acerto de layout (17/12/2026): layout.css compartilhado
injetado em toda tela, voltar só no sistema, fixos sem sobrepor."""
import os, sys
RAIZ = os.path.join(os.path.dirname(__file__), "..")
falhas = []
def checa(cond, msg):
    print(("ok  " if cond else "FALHA ") + msg)
    if not cond: falhas.append(msg)

css = open(os.path.join(RAIZ, "static", "layout.css"), encoding="utf-8").read()
for trecho in ["overflow-x: clip", "padding-bottom: calc(104px",
               ".badge", "white-space: nowrap", "#edras-idiomas",
               "#edras-btn-voltar", "#pwa-instalar-btn",
               ".whats-flutuante", "bottom: calc(76px",
               "#edras-voz-btn", "bottom: calc(84px",
               "@media (max-width: 860px)", "@media print"]:
    checa(trecho in css, f"layout.css cobre: {trecho}")

app = open(os.path.join(RAIZ, "app.py"), encoding="utf-8").read()
checa('"/static/layout.css"' in app or "/static/layout.css" in app,
      "app.py injeta layout.css")
checa("_CAMINHOS_SITE_PUBLICO" in app and "voltar.js" in app,
      "voltar continua só nas telas do sistema")

sw = open(os.path.join(RAIZ, "static", "sw.js"), encoding="utf-8").read()
checa("edras360-v3" in sw and "/static/layout.css" in sw
      and "cache: 'no-store'" in sw,
      "service worker v3 rede-primeiro com layout.css no shell")

print(f"\n{len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)

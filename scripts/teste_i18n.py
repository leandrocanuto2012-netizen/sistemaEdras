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


# Tradutor automatico do navegador nao pode retraduzir e corromper textos
for t in telas + ["seguranca.html", "offline.html"]:
    html = open(os.path.join(RAIZ, "static", t), encoding="utf-8").read()
    checa('name="google" content="notranslate"' in html, f"{t} bloqueia tradutor automatico")
    checa('class="notranslate" translate="no"' in html, f"{t} html notranslate")
for trecho in ["Receive the EDRAS 360° report", "Reciba el informe EDRAS 360°",
               "prepared by consultants, not by a robot",
               "preparado por consultores, no por un robot",
               "What do you want to improve?", "¿Qué busca mejorar?",
               "Enable 2-step verification", "Activar la verificación en 2 pasos",
               "Save notifications", "Guardar notificaciones",
               "bar.setAttribute('translate', 'no')"]:
    checa(trecho in js, f"i18n integro: {trecho}")
for corrompido in ["sobre cabelo", "não por um ladrão", "Receba ou relatório",
                   "tipo de voz você gostaria"]:
    checa(corrompido not in js, f"sem traducao corrompida: {corrompido}")

# Entrada sem virgula no fim vira indexacao (["a"] ["b"] = undefined)
# e derrubava o i18n inteiro em runtime, sumindo o seletor (17/12).
checa(not re.search(r'\"]\s*\n\s*\["', js),
      "nenhuma entrada sem virgula (indexacao acidental)")
checa("if (!e || e.length !== 3) return;" in js,
      "forEach do dicionario ignora entrada malformada")
checa("buildSelector" in js and "edras-idiomas" in js,
      "seletor PT/EN/ES e montado pelo i18n.js")

print("FALHAS:", len(falhas))
sys.exit(1 if falhas else 0)

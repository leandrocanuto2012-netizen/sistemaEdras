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
# Defeito 24/12/2026: injetar voltar.js no PRIMEIRO </body> caía
# dentro da string JS do documento de impressão da APIE, fechava o
# <script> inline e vazava o resto do código como texto no login.
checa('corpo.rpartition("</body>")' in app
      and 'corpo.replace(\n                "</body>"' not in app,
      "voltar.js injeta no ultimo </body>, nunca dentro de string JS")

sw = open(os.path.join(RAIZ, "static", "sw.js"), encoding="utf-8").read()
checa("edras360-v4" in sw and "/static/layout.css" in sw
      and "cache: 'no-store'" in sw,
      "service worker v4 rede-primeiro com layout.css no shell")

admin = open(os.path.join(RAIZ, "static", "admin.html"), encoding="utf-8").read()
for trecho in [".consultoria-grupos", ".consultoria-acoes",
               "grid-template-columns: repeat(4, minmax(0, 1fr))",
               "@media (max-width: 900px)", "@media (max-width: 430px)",
               ".btn-primario", ".btn-secundario", ".btn-perigo",
               'id="card-consultoria-adm"', "Clientes</h3>",
               "Planejamento</h3>", "Conta e avisos</h3>",
               'class="btn btn-primario" href="/static/cadastro-cliente.html"',
               'class="btn btn-secundario" href="/static/sucessao-patrimonial.html"',
               'id="card-limpeza-edras"', 'id="card-confiabilidade-adm"',
               "Visitas às páginas públicas"]:
    checa(trecho in admin, f"console visual padronizado: {trecho}")
inicio = admin.index('id="card-consultoria-adm"')
fim = admin.index("Visitas às páginas públicas", inicio)
card_consultoria = admin[inicio:fim]
checa("<button" not in card_consultoria
      and "background:#c7a66a" not in card_consultoria
      and card_consultoria.count('class="btn ') == 8,
      "consultoria: 8 acoes em grade, sem a>button nem cor solta")
checa("minmax(min(340px, 100%), 1fr)" in admin
      and "overflow-x: clip" in admin,
      "console nao estoura largura no celular")

index_html = open(os.path.join(RAIZ, "static", "index.html"),
                  encoding="utf-8").read()
for modelo in ("76 / 100", "91 / 100", "76 → 91", "21,5%",
               "B → AA", "Rating BACEN: B", 'value="85000"',
               "scoreBaseApi = 76", "score_geral || 76",
               "receita_bruta || 85000"):
    checa(modelo not in index_html,
          f"360 real sem valor de modelo no carregamento: {modelo}")
checa("function neutralizar360Real" in index_html
      and "neutralizar360Real('Carregando…')" in index_html
      and "neutralizar360Real('Erro ao carregar" in index_html
      and "dados360ReaisCarregados" in index_html,
      "carregamento lento/erro do 360 real fica neutro sem demo")
checa("RELATÓRIO DE EXEMPLO" in index_html
      and "DADOS FICTÍCIOS DE DEMONSTRAÇÃO" in index_html,
      "valor ficticio so no exemplo marcado")

limpar_cache = open(os.path.join(RAIZ, "static", "limpar-cache.js"),
                    encoding="utf-8").read()
checa("Limpar cache e atualizar" in admin
      and "Limpar cache e atualizar" in index_html
      and "/static/limpar-cache.js" in admin
      and "/static/limpar-cache.js" in index_html,
      "botao Limpar cache e atualizar no console e no painel")
checa("caches.delete" in limpar_cache
      and "unregister()" in limpar_cache
      and "_cache_limpo" in limpar_cache
      and "localStorage.clear" not in limpar_cache
      and "sessionStorage.clear" not in limpar_cache
      and "removeItem" not in limpar_cache,
      "limpar cache nao apaga sessao nem dado do servidor")
checa("k !== CACHE" in sw and "caches.delete(k)" in sw,
      "versao nova do SW invalida cache antigo automaticamente")

# Ajuste de impressao do relatorio 360 (Leandro 22/12): fonte menor,
# tudo dentro das margens, quebra limpa e Compacto/Normal/Grande.
for trecho in ["@page { size: A4; margin: 18mm 12mm 16mm 12mm; }",
               ".impressao-normal", ".impressao-grande",
               "--rel-fonte-print: 9.5pt", "--rel-fonte-print: 10.5pt",
               "--rel-fonte-print: 12pt",
               'data-ajuste-impressao="compacto"',
               'data-ajuste-impressao="normal"',
               'data-ajuste-impressao="grande"',
               "function aplicarAjusteImpressao",
               "function restaurarAjusteImpressao",
               "edras-ajuste-impressao",
               "function sincronizarCabecalhoImpressao",
               "beforeprint",
               'class="rel-cabecalho-pagina"',
               'class="rel-rodape-pagina"',
               'class="rel-marca-pagina"',
               "position: fixed; top: 6mm",
               "background-size: 130mm auto; opacity: .19",
               "background-repeat: repeat-y",
               "opacity: .21",
               "display: table-header-group",
               "orphans: 3; widows: 3",
               "break-before: page",
               "grid-template-columns: repeat(2, minmax(0, 1fr)) !important",
               "max-height: 235mm"]:
    checa(trecho in index_html, f"impressao relatorio: {trecho}")
checa(index_html.count('data-ajuste-impressao=') == 6,
      "ajuste Compacto/Normal/Grande no relatorio e nos exemplos")
checa("padding: 18mm 14mm" not in index_html,
      "sem margem dupla antiga estourando a pagina")

# Topo do Console ADM em tela estreita: e-mail e botoes nao cortam.
for trecho in ['class="topo-marca"', 'class="topo-acoes"',
               ".topo-acoes { display: flex",
               "flex-wrap: wrap; min-width: 0; flex: 1 1 420px",
               "#sessao-topo-adm { overflow-wrap: anywhere; }",
               "header { flex-direction: column; align-items: stretch; }",
               ".topo-acoes > button { flex: 1 1 170px; }"]:
    checa(trecho in admin, f"topo console estreito: {trecho}")

print(f"\n{len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)

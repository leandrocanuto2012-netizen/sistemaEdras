"""Titulo da empresa aberta no relatorio 360 (pedido Leandro 22/12).

Admin entra no 360 da empresa Ze: nome do Ze no topo, relatorios
embaixo. Sai e volta para a carteira: nome some. Vale cabecalho da
tela, titulo do relatorio/PDF, TXT e aba do navegador.
"""
import os
import sys

RAIZ = os.path.join(os.path.dirname(__file__), "..")
falhas = []


def checa(cond, msg):
    print(("ok  " if cond else "FALHA ") + msg)
    if not cond:
        falhas.append(msg)


html = open(os.path.join(RAIZ, "static", "index.html"), encoding="utf-8").read()
i18n = open(os.path.join(RAIZ, "static", "i18n.js"), encoding="utf-8").read()
admin = open(os.path.join(RAIZ, "static", "admin.html"), encoding="utf-8").read()

# Cabecalho dentro da visao da empresa, antes das abas/relatorios,
# nascendo escondido (carteira nao mostra nome de empresa nenhuma).
pos_visao = html.index('id="visao-cliente"')
pos_cabecalho = html.index('id="cabecalho-empresa-atual"')
pos_abas = html.index('class="fichario-bar"')
checa(pos_visao < pos_cabecalho < pos_abas,
      "nome da empresa no topo, relatorios embaixo")
checa('id="cabecalho-empresa-atual" class="no-print" style="display:none;' in html,
      "cabecalho nasce escondido fora da empresa")
checa('<h1 id="titulo-empresa-atual"' in html,
      "nome da empresa e o titulo principal da tela")

# Titulo do relatorio executivo/PDF carrega o nome junto.
checa('<span>Relatório Executivo 360°</span><span id="titulo-relatorio-empresa"></span>' in html,
      "titulo do relatorio/PDF tem lugar do nome da empresa")
checa(html.index('id="ficha-6"') < html.index('id="titulo-relatorio-empresa"'),
      "titulo com nome fica dentro da area impressa do relatorio")

# Uma funcao so alimenta cabecalho, relatorio e aba; nome via
# textContent (sem HTML injetado pelo nome da empresa).
for trecho in [
        "function atualizarTituloEmpresaAtual(nome, rotulo, subtitulo)",
        "titulo.textContent = valido ? limpo : ''",
        "tituloRelatorio.textContent = valido ? ` — ${limpo}` : ''",
        "document.title = valido",
        "`${limpo} — Relatório 360° | EDRAS 360°`",
        "function limparTituloEmpresaAtual()"]:
    checa(trecho in html, f"titulo da empresa: {trecho}")

# Entrar na empresa (admin inspecionando ou cliente no resumo) coloca
# o nome; voltar para o console unico limpa antes de sair.
checa("inspecionandoEmpresaComoAdmin = true;" in html
      and "atualizarTituloEmpresaAtual(nome);" in html,
      "admin abrindo o 360 da empresa poe o nome no titulo")
checa("atualizarTituloEmpresaAtual(clienteAtualInfo.nome);" in html,
      "cliente/resumo 360 poe o nome da propria empresa no titulo")
pos_aplicar = html.index("function aplicarSessaoNaTela()")
pos_limpar = html.index("limparTituloEmpresaAtual();", pos_aplicar)
# Console unico (22/12): voltar e sair para /static/admin.html, onde
# nao ha nome de empresa no titulo; a limpeza acontece antes.
pos_console = html.index("window.location.href = '/static/admin.html';",
                         pos_aplicar)
checa(pos_aplicar < pos_limpar < pos_console,
      "voltar para o console limpa o nome antes de sair da empresa")

# Recalcular dentro da inspecao nao troca o titulo pela empresa do ADM.
checa("if (data.empresa && !inspecionandoEmpresaComoAdmin)" in html,
      "resumo nao sobrescreve a empresa inspecionada")

# TXT do dossie tambem identifica a empresa logo no cabecalho.
checa("`Empresa: ${clienteAtualInfo.nome}`" in html,
      "TXT do relatorio traz a empresa no cabecalho")

# Diagnostico da ponte no console ADM ja titulava pela empresa; trava.
checa("Relatório EDRAS 360° — ${escHtml(empresa.nome" in admin,
      "diagnostico do console ADM titula pela empresa")

# Idiomas: textos novos traduzidos e titulo dinamico nao e apagado
# pelo i18n ao trocar PT/EN/ES.
for trecho in ["Relatórios 360° da empresa", "Company 360° reports",
               "Informes 360° de la empresa",
               "document.title !== titleApplied"]:
    checa(trecho in i18n, f"i18n do titulo: {trecho}")

print(f"\n{len(falhas)} falha(s)")
sys.exit(1 if falhas else 0)
